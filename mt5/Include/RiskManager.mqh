//+------------------------------------------------------------------+
//|                                                  RiskManager.mqh |
//|   AegisQuant MT5 - Independent Capital Protection & Lot Sizing   |
//|   FINAL AUTHORITY: Python AI & Web UI CANNOT bypass this guard.  |
//+------------------------------------------------------------------+
#property strict

#include <Trade/Trade.mqh>
#include "ConfigProfiles.mqh"

struct SRiskPolicy
{
   double riskPerTradePct;        // Default 0.25% (clamped to 0.10% in initial live mode)
   double maxRiskPerTradePct;     // Hard cap 0.50%
   double maxDailyLossPct;        // Default 2.00% (clamped to 1.00% in initial live mode)
   double maxAccountDrawdownPct;  // Default 6.00% (emergency protection mode)
   double minRiskReward;          // Default 1.50
   int    maxSimultaneousPos;     // Default 3 (clamped to 2 in initial live mode)
   int    maxPerSymbol;           // Default 1
   int    maxCorrelatedPerGroup;  // Default 2
   bool   allowLiveTrading;       // Must remain false until explicit auth
   bool   liveInitialValidation;  // Phase 5: enforces 0.10% risk & 1.00% daily cap on live start
   long   magicNumber;
};

class CRiskGuard
{
private:
   SRiskPolicy m_policy;
   double      m_peakEquity;
   double      m_dayStartEquity;
   int         m_lastDayOfYear;
   bool        m_dailyLossSuspended;
   bool        m_emergencyProtectionMode;
   string      m_haltReason;

public:
   CRiskGuard()
   {
      m_policy.riskPerTradePct       = 0.25;
      m_policy.maxRiskPerTradePct    = 0.50;
      m_policy.maxDailyLossPct       = 2.00;
      m_policy.maxAccountDrawdownPct = 6.00;
      m_policy.minRiskReward         = 1.50;
      m_policy.maxSimultaneousPos    = 3;
      m_policy.maxPerSymbol          = 1;
      m_policy.maxCorrelatedPerGroup = 2;
      m_policy.allowLiveTrading      = false;
      m_policy.liveInitialValidation = true;
      m_policy.magicNumber           = 20261128;

      m_peakEquity              = AccountInfoDouble(ACCOUNT_EQUITY);
      m_dayStartEquity          = m_peakEquity;
      MqlDateTime dt;
      TimeToStruct(TimeGMT(), dt);
      m_lastDayOfYear           = dt.day_of_year;
      m_dailyLossSuspended      = false;
      m_emergencyProtectionMode = false;
      m_haltReason              = "";
   }

   void Configure(const SRiskPolicy &policy)
   {
      m_policy = policy;
      if(m_policy.riskPerTradePct > m_policy.maxRiskPerTradePct)
         m_policy.riskPerTradePct = m_policy.maxRiskPerTradePct;
      if(m_policy.maxRiskPerTradePct > 0.50)
         m_policy.maxRiskPerTradePct = 0.50;
      if(m_policy.minRiskReward < 1.50)
         m_policy.minRiskReward = 1.50;

      // Phase 5: Initial Live Validation hard-clamps risk to 0.10%, daily loss to 1.00%, max 2 positions
      ENUM_ACCOUNT_TRADE_MODE mode = (ENUM_ACCOUNT_TRADE_MODE)AccountInfoInteger(ACCOUNT_TRADE_MODE);
      if(mode == ACCOUNT_TRADE_MODE_REAL && m_policy.liveInitialValidation)
      {
         m_policy.riskPerTradePct    = MathMin(m_policy.riskPerTradePct, 0.10);
         m_policy.maxRiskPerTradePct = MathMin(m_policy.maxRiskPerTradePct, 0.15);
         m_policy.maxDailyLossPct    = MathMin(m_policy.maxDailyLossPct, 1.00);
         m_policy.maxSimultaneousPos = MathMin(m_policy.maxSimultaneousPos, 2);
      }
   }

   bool IsHalted() const { return m_emergencyProtectionMode; }
   bool IsDailySuspended() const { return m_dailyLossSuspended; }
   string GetHaltReason() const { return m_haltReason; }
   long GetMagicNumber() const { return m_policy.magicNumber; }

   void UpdateEquityTracking()
   {
      double eq = AccountInfoDouble(ACCOUNT_EQUITY);
      if(eq > m_peakEquity)
         m_peakEquity = eq;

      MqlDateTime dt;
      TimeToStruct(TimeGMT(), dt);
      if(dt.day_of_year != m_lastDayOfYear)
      {
         m_lastDayOfYear = dt.day_of_year;
         m_dayStartEquity = eq;
         m_dailyLossSuspended = false; // Daily limit resets at new UTC day; 6% emergency NEVER auto-resets
      }
   }

   bool CheckLiveDeploymentGate(string &outReason)
   {
      ENUM_ACCOUNT_TRADE_MODE mode = (ENUM_ACCOUNT_TRADE_MODE)AccountInfoInteger(ACCOUNT_TRADE_MODE);
      if(mode == ACCOUNT_TRADE_MODE_REAL && !m_policy.allowLiveTrading)
      {
         outReason = "LIVE_ACCOUNT_LOCKED_WITHOUT_EXPLICIT_AUTHORIZATION";
         return false;
      }
      return true;
   }

   double GetCurrentDrawdownPct() const
   {
      double eq = AccountInfoDouble(ACCOUNT_EQUITY);
      if(m_peakEquity <= 0.0) return 0.0;
      double dd = ((m_peakEquity - eq) / m_peakEquity) * 100.0;
      return MathMax(0.0, dd);
   }

   // ACCOUNT_EQUITY already reflects closed PnL, floating PnL, commissions & swaps
   double GetDailyLossPct() const
   {
      double eq = AccountInfoDouble(ACCOUNT_EQUITY);
      if(m_dayStartEquity <= 0.0) return 0.0;
      double loss = ((m_dayStartEquity - eq) / m_dayStartEquity) * 100.0;
      return MathMax(0.0, loss);
   }

   bool CheckAccountCircuitBreakers()
   {
      UpdateEquityTracking();
      double dailyLoss = GetDailyLossPct();
      double totalDD   = GetCurrentDrawdownPct();

      // 6% Max Equity Drawdown -> Emergency Protection Mode (requires manual authorization to resume)
      if(totalDD >= m_policy.maxAccountDrawdownPct)
      {
         m_emergencyProtectionMode = true;
         m_dailyLossSuspended = true;
         m_haltReason = StringFormat("EMERGENCY_PROTECTION_MODE: MAX_DRAWDOWN_REACHED (%.2f%% >= %.2f%%)", totalDD, m_policy.maxAccountDrawdownPct);
         return false;
      }

      // 2% Daily Loss -> Suspend new entries for the day, keep managing open positions
      if(dailyLoss >= m_policy.maxDailyLossPct)
      {
         m_dailyLossSuspended = true;
         m_haltReason = StringFormat("DAILY_LOSS_SUSPENDED (%.2f%% >= %.2f%%)", dailyLoss, m_policy.maxDailyLossPct);
      }

      return !m_emergencyProtectionMode;
   }

   int CountManagedPositions(const string filterSymbol = "", const string filterCorrGroup = "")
   {
      int count = 0;
      int total = PositionsTotal();
      for(int i = 0; i < total; i++)
      {
         ulong ticket = PositionGetTicket(i);
         if(ticket == 0) continue;
         if(PositionGetInteger(POSITION_MAGIC) != m_policy.magicNumber) continue;

         string posSym = PositionGetString(POSITION_SYMBOL);
         if(filterSymbol != "" && posSym == filterSymbol)
            count++;
         else if(filterCorrGroup != "")
         {
            SInstrumentProfile prof;
            if(CInstrumentConfigManager::GetProfile(posSym, prof) && prof.correlationGroup == filterCorrGroup)
               count++;
         }
         else if(filterSymbol == "" && filterCorrGroup == "")
            count++;
      }
      return count;
   }

   bool ValidateNewTrade(const SInstrumentProfile &profile,
                         const string brokerSymbol,
                         const double entryPrice,
                         const double stopLoss,
                         const double takeProfit,
                         const double currentSpreadPoints,
                         string &outRejectReason)
   {
      if(!CheckLiveDeploymentGate(outRejectReason))
         return false;

      if(!CheckAccountCircuitBreakers())
      {
         outRejectReason = m_haltReason;
         return false;
      }

      if(m_dailyLossSuspended)
      {
         outRejectReason = "DAILY_LOSS_LIMIT_SUSPENDS_NEW_ENTRIES";
         return false;
      }

      if(stopLoss <= 0.0 || takeProfit <= 0.0)
      {
         outRejectReason = "PROTECTIVE_SL_OR_TP_MISSING";
         return false;
      }

      double point = SymbolInfoDouble(brokerSymbol, SYMBOL_POINT);
      int stopsLevel = (int)SymbolInfoInteger(brokerSymbol, SYMBOL_TRADE_STOPS_LEVEL);
      double slDist = MathAbs(entryPrice - stopLoss);
      double tpDist = MathAbs(takeProfit - entryPrice);
      if(slDist <= 0.0 || (stopsLevel > 0 && point > 0.0 && slDist < stopsLevel * point))
      {
         outRejectReason = "SL_BELOW_EXNESS_STOP_LEVEL_RESTRICTION";
         return false;
      }

      double rr = tpDist / slDist;
      if(rr < m_policy.minRiskReward)
      {
         outRejectReason = StringFormat("RR_BELOW_MIN (%.2f < %.2f)", rr, m_policy.minRiskReward);
         return false;
      }

      if(currentSpreadPoints > profile.maxSpreadPoints)
      {
         outRejectReason = StringFormat("SPREAD_TOO_WIDE (%.1f > %d)", currentSpreadPoints, profile.maxSpreadPoints);
         return false;
      }

      if(CountManagedPositions() >= m_policy.maxSimultaneousPos)
      {
         outRejectReason = "MAX_SIMULTANEOUS_POSITIONS_REACHED";
         return false;
      }

      if(CountManagedPositions(brokerSymbol) >= m_policy.maxPerSymbol)
      {
         outRejectReason = "DUPLICATE_SYMBOL_POSITION_BLOCKED";
         return false;
      }

      if(CountManagedPositions("", profile.correlationGroup) >= m_policy.maxCorrelatedPerGroup)
      {
         outRejectReason = "CORRELATED_EXPOSURE_LIMIT_REACHED";
         return false;
      }

      return true;
   }

   double CalculateEquityLotSize(const SInstrumentProfile &profile,
                                 const string brokerSymbol,
                                 const ENUM_ORDER_TYPE orderType,
                                 const double entryPrice,
                                 const double stopLoss,
                                 string &outReason)
   {
      double equity = AccountInfoDouble(ACCOUNT_EQUITY);
      if(equity <= 0.0) { outReason = "NON_POSITIVE_EQUITY"; return 0.0; }

      double riskPct = MathMin(m_policy.riskPerTradePct, m_policy.maxRiskPerTradePct);
      double riskBudget = equity * (riskPct / 100.0) * profile.positionSizeDampener;
      double maxRiskBudget = equity * (m_policy.maxRiskPerTradePct / 100.0);

      double slDistance = MathAbs(entryPrice - stopLoss);
      double tickSize   = SymbolInfoDouble(brokerSymbol, SYMBOL_TRADE_TICK_SIZE);
      double tickValue  = SymbolInfoDouble(brokerSymbol, SYMBOL_TRADE_TICK_VALUE_LOSS);
      if(tickValue <= 0.0) tickValue = SymbolInfoDouble(brokerSymbol, SYMBOL_TRADE_TICK_VALUE);

      double volStep    = SymbolInfoDouble(brokerSymbol, SYMBOL_VOLUME_STEP);
      double volMin     = SymbolInfoDouble(brokerSymbol, SYMBOL_VOLUME_MIN);
      double volMax     = SymbolInfoDouble(brokerSymbol, SYMBOL_VOLUME_MAX);

      if(tickSize <= 0.0 || tickValue <= 0.0 || slDistance <= 0.0 || volStep <= 0.0)
      {
         outReason = "INVALID_EXNESS_SYMBOL_SPECS";
         return 0.0;
      }

      double lossPerLot = (slDistance / tickSize) * tickValue;
      if(lossPerLot <= 0.0) { outReason = "ZERO_LOSS_PER_LOT"; return 0.0; }

      double rawLots = riskBudget / lossPerLot;
      double finalLots = 0.0;

      // Strict capital-adaptive guard: reject if minimum lot exceeds configured hard risk limit
      if(rawLots < volMin)
      {
         if((volMin * lossPerLot) > maxRiskBudget)
         {
            outReason = StringFormat("MIN_LOT_EXCEEDS_MAX_RISK (%.2f%% > %.2f%%)",
                                     ((volMin * lossPerLot) / equity) * 100.0, m_policy.maxRiskPerTradePct);
            return 0.0;
         }
         finalLots = volMin;
      }
      else
      {
         double stepped = MathFloor(rawLots / volStep) * volStep;
         finalLots = MathMax(volMin, MathMin(volMax, NormalizeDouble(stepped, 2)));
      }

      // Verify free margin sufficiency on Exness Standard account
      double reqMargin = 0.0;
      if(OrderCalcMargin(orderType, brokerSymbol, finalLots, entryPrice, reqMargin))
      {
         if(reqMargin > AccountInfoDouble(ACCOUNT_MARGIN_FREE) * 0.85)
         {
            outReason = "INSUFFICIENT_FREE_MARGIN";
            return 0.0;
         }
      }

      outReason = "OK";
      return finalLots;
   }

   void EmergencyCloseAllAndHalt(CTrade &trade, const string reason)
   {
      m_emergencyProtectionMode = true;
      m_dailyLossSuspended = true;
      m_haltReason = reason;
      int total = PositionsTotal();
      for(int i = total - 1; i >= 0; i--)
      {
         ulong ticket = PositionGetTicket(i);
         if(ticket == 0) continue;
         if(PositionGetInteger(POSITION_MAGIC) != m_policy.magicNumber) continue;
         trade.PositionClose(ticket);
      }
      Print("[CRITICAL][EMERGENCY_PROTECTION_MODE] ", reason);
   }
};
//+------------------------------------------------------------------+
