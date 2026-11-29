//+------------------------------------------------------------------+
//|                                                 TradeManager.mqh |
//| AegisQuant MT5 - Automated Trade Protection & Management Engine  |
//| INVARIANT: Never widens a stop-loss; never leaves pos without SL.|
//+------------------------------------------------------------------+
#property strict

#include <Trade/Trade.mqh>
#include "ConfigProfiles.mqh"
#include "TechnicalIndicators.mqh"

struct STrackedPosition
{
   ulong  ticket;
   string symbol;
   double initialSl;
   double atrAtEntry;
   bool   breakevenDone;
   bool   partialClosed;
};

class CTradeManager
{
private:
   STrackedPosition m_records[];
   long             m_magic;

   int FindRecord(const ulong ticket)
   {
      int n = ArraySize(m_records);
      for(int i = 0; i < n; i++)
         if(m_records[i].ticket == ticket) return i;
      return -1;
   }

   // Pure invariant guard: SL may ONLY move in profit direction
   bool IsValidTighterSL(const bool isBuy, const double currentSl, const double newSl)
   {
      if(newSl <= 0.0) return false;
      if(currentSl <= 0.0) return true; // Attaching missing protective SL
      if(isBuy)  return (newSl > currentSl);
      return (newSl < currentSl);
   }

public:
   CTradeManager(long magic = 20261128) : m_magic(magic) {}

   void SetMagic(long magic) { m_magic = magic; }

   void RegisterPosition(const ulong ticket, const string symbol, const double initialSl, const double atr)
   {
      if(FindRecord(ticket) >= 0) return;
      int n = ArraySize(m_records);
      ArrayResize(m_records, n + 1);
      m_records[n].ticket        = ticket;
      m_records[n].symbol        = symbol;
      m_records[n].initialSl     = initialSl;
      m_records[n].atrAtEntry    = atr;
      m_records[n].breakevenDone = false;
      m_records[n].partialClosed = false;
   }

   void ReconcileWithTerminal()
   {
      // Add any MT5 positions missing from internal tracker (e.g. after terminal restart)
      int total = PositionsTotal();
      for(int i = 0; i < total; i++)
      {
         ulong ticket = PositionGetTicket(i);
         if(ticket == 0) continue;
         if(PositionGetInteger(POSITION_MAGIC) != m_magic) continue;
         if(FindRecord(ticket) < 0)
         {
            string sym = PositionGetString(POSITION_SYMBOL);
            double sl  = PositionGetDouble(POSITION_SL);
            double atr = CTechnicalGuard::GetClosedATR(sym, PERIOD_M5, 14, 1);
            RegisterPosition(ticket, sym, sl, atr);
         }
      }

      // Prune closed tickets from internal tracker
      for(int j = ArraySize(m_records) - 1; j >= 0; j--)
      {
         if(!PositionSelectByTicket(m_records[j].ticket))
         {
            int last = ArraySize(m_records) - 1;
            if(j != last) m_records[j] = m_records[last];
            ArrayResize(m_records, last);
         }
      }
   }

   void ManageOpenPositions(CTrade &trade)
   {
      ReconcileWithTerminal();
      int total = PositionsTotal();

      for(int i = total - 1; i >= 0; i--)
      {
         ulong ticket = PositionGetTicket(i);
         if(ticket == 0) continue;
         if(PositionGetInteger(POSITION_MAGIC) != m_magic) continue;

         string sym = PositionGetString(POSITION_SYMBOL);
         SInstrumentProfile profile;
         CInstrumentConfigManager::GetProfile(sym, profile);

         int idx = FindRecord(ticket);
         if(idx < 0) continue;

         ENUM_POSITION_TYPE ptype = (ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE);
         bool isBuy       = (ptype == POSITION_TYPE_BUY);
         double openPrice = PositionGetDouble(POSITION_PRICE_OPEN);
         double currentSl = PositionGetDouble(POSITION_SL);
         double currentTp = PositionGetDouble(POSITION_TP);
         double volume    = PositionGetDouble(POSITION_VOLUME);
         datetime openTime = (datetime)PositionGetInteger(POSITION_TIME);
         int digits       = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
         double bid       = SymbolInfoDouble(sym, SYMBOL_BID);
         double ask       = SymbolInfoDouble(sym, SYMBOL_ASK);
         double curPrice  = isBuy ? bid : ask;

         double atr = m_records[idx].atrAtEntry;
         if(atr <= 0.0)
            atr = CTechnicalGuard::GetClosedATR(sym, PERIOD_M5, 14, 1);

         // 1. Ensure position ALWAYS has a protective stop-loss
         if(currentSl <= 0.0 && atr > 0.0)
         {
            double emgSlDist = atr * profile.slAtrMultiplier;
            double emgSl = NormalizeDouble(isBuy ? (openPrice - emgSlDist) : (openPrice + emgSlDist), digits);
            trade.PositionModify(ticket, emgSl, currentTp);
            m_records[idx].initialSl = emgSl;
            currentSl = emgSl;
         }

         // 2. Maximum trade duration rule
         int elapsedMinutes = (int)((TimeCurrent() - openTime) / 60);
         if(elapsedMinutes >= profile.maxDurationMinutes)
         {
            trade.PositionClose(ticket);
            continue;
         }

         double initRisk = MathAbs(openPrice - m_records[idx].initialSl);
         if(initRisk <= 0.0) continue;
         double favMove = isBuy ? (curPrice - openPrice) : (openPrice - curPrice);
         double currentR = favMove / initRisk;

         // 3. Break-Even Protection + Profit Locking
         if(!m_records[idx].breakevenDone && currentR >= profile.breakevenRr)
         {
            double lockOffset = atr * 0.12;
            double beSl = NormalizeDouble(isBuy ? (openPrice + lockOffset) : (openPrice - lockOffset), digits);
            if(IsValidTighterSL(isBuy, currentSl, beSl))
            {
               if(trade.PositionModify(ticket, beSl, currentTp))
               {
                  currentSl = beSl;
                  m_records[idx].breakevenDone = true;
               }
            }
         }

         // 4. Partial Close at partialCloseRr
         double minLot  = SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN);
         double lotStep = SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP);
         if(!m_records[idx].partialClosed && currentR >= profile.partialCloseRr && volume >= minLot * 2.0)
         {
            double closeVol = MathFloor((volume * profile.partialClosePct) / lotStep) * lotStep;
            closeVol = NormalizeDouble(closeVol, 2);
            if(closeVol >= minLot && (volume - closeVol) >= minLot)
            {
               if(trade.PositionClosePartial(ticket, closeVol))
                  m_records[idx].partialClosed = true;
            }
         }

         // 5. ATR Trailing Stop (Strictly tightens, NEVER widens SL)
         if(currentR >= 1.10 && atr > 0.0)
         {
            double trailDist = atr * profile.trailingAtrMult;
            double candTrail = NormalizeDouble(isBuy ? (curPrice - trailDist) : (curPrice + trailDist), digits);
            if(IsValidTighterSL(isBuy, currentSl, candTrail))
               trade.PositionModify(ticket, candTrail, currentTp);
         }
      }
   }
};
//+------------------------------------------------------------------+
