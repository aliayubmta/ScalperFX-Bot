//+------------------------------------------------------------------+
//|                                          TechnicalIndicators.mqh |
//|   AegisQuant MT5 - Closed-Candle Indicators & Local Fail-Safe    |
//+------------------------------------------------------------------+
#property strict

#include "ConfigProfiles.mqh"

class CTechnicalGuard
{
public:
   static double GetClosedATR(const string symbol, ENUM_TIMEFRAMES tf = PERIOD_M5, int period = 14, int shift = 1)
   {
      int handle = iATR(symbol, tf, period);
      if(handle == INVALID_HANDLE) return 0.0;
      double buf[];
      ArraySetAsSeries(buf, true);
      double val = 0.0;
      if(CopyBuffer(handle, 0, shift, 1, buf) == 1)
         val = buf[0];
      IndicatorRelease(handle);
      return val;
   }

   static double GetClosedEMA(const string symbol, ENUM_TIMEFRAMES tf, int period, int shift = 1)
   {
      int handle = iMA(symbol, tf, period, 0, MODE_EMA, PRICE_CLOSE);
      if(handle == INVALID_HANDLE) return 0.0;
      double buf[];
      ArraySetAsSeries(buf, true);
      double val = 0.0;
      if(CopyBuffer(handle, 0, shift, 1, buf) == 1)
         val = buf[0];
      IndicatorRelease(handle);
      return val;
   }

   static bool PassesLocalVolatilityFilter(const SInstrumentProfile &profile, double &outAtr)
   {
      outAtr = GetClosedATR(profile.symbol, PERIOD_M5, 14, 1);
      if(outAtr <= 0.0) return false;
      if(outAtr < profile.minAtr || outAtr > profile.maxAtr)
         return false;

      // Gold abnormal spike guard against recent 20-bar average ATR
      if(profile.isGold)
      {
         int handle = iATR(profile.symbol, PERIOD_M5, 14);
         if(handle != INVALID_HANDLE)
         {
            double buf[];
            ArraySetAsSeries(buf, true);
            if(CopyBuffer(handle, 0, 1, 20, buf) == 20)
            {
               double sum = 0.0;
               for(int i = 0; i < 20; i++) sum += buf[i];
               double avg = sum / 20.0;
               if(avg > 0.0 && (outAtr / avg) > profile.spikeAtrAbortRatio)
               {
                  IndicatorRelease(handle);
                  return false;
               }
            }
            IndicatorRelease(handle);
         }
      }
      return true;
   }

   static bool IsFailSafeTrendAligned(const string symbol, const string direction)
   {
      double h1Close = iClose(symbol, PERIOD_H1, 1);
      double h1Ema50 = GetClosedEMA(symbol, PERIOD_H1, 50, 1);
      double m15Close = iClose(symbol, PERIOD_M15, 1);
      double m15Ema20 = GetClosedEMA(symbol, PERIOD_M15, 20, 1);

      if(h1Ema50 <= 0.0 || m15Ema20 <= 0.0) return false;
      if(direction == "BUY")
         return (h1Close > h1Ema50 && m15Close > m15Ema20);
      if(direction == "SELL")
         return (h1Close < h1Ema50 && m15Close < m15Ema20);
      return false;
   }
};
//+------------------------------------------------------------------+
