//+------------------------------------------------------------------+
//|                                               ConfigProfiles.mqh |
//|     AegisQuant MT5 - Per-Instrument & Dedicated Gold Profiles    |
//+------------------------------------------------------------------+
#property strict

enum ENUM_ASSET_CLASS
{
   ASSET_FOREX_MAJOR = 0,
   ASSET_GOLD_XAU    = 1,
   ASSET_CUSTOM_FX   = 2
};

struct SInstrumentProfile
{
   string            symbol;
   ENUM_ASSET_CLASS  assetClass;
   bool              enabled;
   bool              isGold;
   int               maxSpreadPoints;
   int               maxSlippagePoints;
   double            minAtr;
   double            maxAtr;
   double            spikeAtrAbortRatio;
   double            slAtrMultiplier;
   double            minSlPips;
   double            maxSlPips;
   double            tpRrRatio;
   double            breakevenRr;
   double            partialCloseRr;
   double            partialClosePct;
   double            trailingAtrMult;
   int               maxDurationMinutes;
   double            positionSizeDampener;
   int               sessionStartUtcHour;
   int               sessionEndUtcHour;
   string            correlationGroup;
};

class CInstrumentConfigManager
{
public:
   static bool GetProfile(const string rawSymbol, SInstrumentProfile &out)
   {
      string sym = rawSymbol;
      StringToUpper(sym);

      out.symbol = sym;
      out.enabled = true;
      out.isGold = false;
      out.spikeAtrAbortRatio = 2.5;
      out.positionSizeDampener = 1.0;
      out.breakevenRr = 0.85;
      out.partialCloseRr = 1.00;
      out.partialClosePct = 0.50;
      out.maxSlippagePoints = 12;

      // Dedicated Gold (XAUUSD) Profile - never treated like ordinary FX pairs
      if(StringFind(sym, "XAU") >= 0)
      {
         out.assetClass           = ASSET_GOLD_XAU;
         out.isGold               = true;
         out.maxSpreadPoints      = 38;
         out.maxSlippagePoints    = 30;
         out.minAtr               = 0.85;
         out.maxAtr               = 6.50;
         out.spikeAtrAbortRatio   = 2.30;
         out.slAtrMultiplier      = 1.85;
         out.minSlPips            = 25.0;  // $2.50 minimum SL distance
         out.maxSlPips            = 95.0;  // $9.50 maximum SL distance
         out.tpRrRatio            = 2.10;
         out.breakevenRr          = 1.00;
         out.partialCloseRr       = 1.15;
         out.partialClosePct      = 0.50;
         out.trailingAtrMult      = 1.45;
         out.maxDurationMinutes   = 120;
         out.positionSizeDampener = 0.80;  // 20% volatility buffer on Gold sizing
         out.sessionStartUtcHour  = 8;
         out.sessionEndUtcHour    = 17;
         out.correlationGroup     = "GOLD_BULLION";
         return true;
      }

      if(StringFind(sym, "EURUSD") >= 0)
      {
         out.assetClass = ASSET_FOREX_MAJOR;
         out.maxSpreadPoints = 15;
         out.minAtr = 0.00025; out.maxAtr = 0.00220;
         out.slAtrMultiplier = 1.40; out.minSlPips = 6.0; out.maxSlPips = 22.0;
         out.tpRrRatio = 1.80; out.trailingAtrMult = 1.10; out.maxDurationMinutes = 180;
         out.sessionStartUtcHour = 7; out.sessionEndUtcHour = 17;
         out.correlationGroup = "USD_MAJOR_INV";
         return true;
      }
      if(StringFind(sym, "GBPUSD") >= 0)
      {
         out.assetClass = ASSET_FOREX_MAJOR;
         out.maxSpreadPoints = 20;
         out.minAtr = 0.00035; out.maxAtr = 0.00300;
         out.slAtrMultiplier = 1.50; out.minSlPips = 8.0; out.maxSlPips = 28.0;
         out.tpRrRatio = 1.90; out.breakevenRr = 0.90; out.trailingAtrMult = 1.20;
         out.maxDurationMinutes = 160;
         out.sessionStartUtcHour = 7; out.sessionEndUtcHour = 17;
         out.correlationGroup = "USD_MAJOR_INV";
         return true;
      }
      if(StringFind(sym, "USDJPY") >= 0)
      {
         out.assetClass = ASSET_FOREX_MAJOR;
         out.maxSpreadPoints = 18;
         out.minAtr = 0.030; out.maxAtr = 0.280;
         out.slAtrMultiplier = 1.45; out.minSlPips = 7.0; out.maxSlPips = 25.0;
         out.tpRrRatio = 1.80; out.trailingAtrMult = 1.15; out.maxDurationMinutes = 180;
         out.sessionStartUtcHour = 0; out.sessionEndUtcHour = 17;
         out.correlationGroup = "USD_JPY_PAIR";
         return true;
      }
      if(StringFind(sym, "USDCHF") >= 0)
      {
         out.assetClass = ASSET_FOREX_MAJOR;
         out.maxSpreadPoints = 18;
         out.minAtr = 0.00022; out.maxAtr = 0.00200;
         out.slAtrMultiplier = 1.40; out.minSlPips = 6.0; out.maxSlPips = 20.0;
         out.tpRrRatio = 1.75; out.trailingAtrMult = 1.10; out.maxDurationMinutes = 180;
         out.sessionStartUtcHour = 7; out.sessionEndUtcHour = 16;
         out.correlationGroup = "USD_MAJOR_DIR";
         return true;
      }
      if(StringFind(sym, "USDCAD") >= 0)
      {
         out.assetClass = ASSET_FOREX_MAJOR;
         out.maxSpreadPoints = 20;
         out.minAtr = 0.00028; out.maxAtr = 0.00240;
         out.slAtrMultiplier = 1.45; out.minSlPips = 7.0; out.maxSlPips = 24.0;
         out.tpRrRatio = 1.80; out.breakevenRr = 0.90; out.trailingAtrMult = 1.15;
         out.maxDurationMinutes = 180;
         out.sessionStartUtcHour = 12; out.sessionEndUtcHour = 19;
         out.correlationGroup = "USD_COMMODITY";
         return true;
      }
      if(StringFind(sym, "AUDUSD") >= 0 || StringFind(sym, "NZDUSD") >= 0)
      {
         out.assetClass = ASSET_FOREX_MAJOR;
         out.maxSpreadPoints = (StringFind(sym, "NZDUSD") >= 0) ? 22 : 18;
         out.minAtr = 0.00020; out.maxAtr = 0.00190;
         out.slAtrMultiplier = 1.40; out.minSlPips = 6.0; out.maxSlPips = 20.0;
         out.tpRrRatio = 1.75; out.trailingAtrMult = 1.10; out.maxDurationMinutes = 180;
         out.sessionStartUtcHour = 0; out.sessionEndUtcHour = 16;
         out.correlationGroup = "COMMODITY_FX_INV";
         return true;
      }

      // Custom broker-supported FX symbol fallback profile
      out.assetClass = ASSET_CUSTOM_FX;
      out.maxSpreadPoints = 25;
      bool isJpy = (StringFind(sym, "JPY") >= 0);
      out.minAtr = isJpy ? 0.025 : 0.00025;
      out.maxAtr = isJpy ? 0.300 : 0.00250;
      out.slAtrMultiplier = 1.50;
      out.minSlPips = 7.0;
      out.maxSlPips = 25.0;
      out.tpRrRatio = 1.80;
      out.trailingAtrMult = 1.15;
      out.maxDurationMinutes = 180;
      out.sessionStartUtcHour = 7;
      out.sessionEndUtcHour = 17;
      out.correlationGroup = "CUSTOM_FX";
      return true;
   }

   static double GetPipSize(const string symbol)
   {
      if(StringFind(symbol, "XAU") >= 0)
         return 0.10;
      int digits = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
      if(digits == 3 || digits == 2)
         return 0.01;
      return 0.0001;
   }

   static bool IsWithinTradingSession(const SInstrumentProfile &profile)
   {
      MqlDateTime dt;
      TimeToStruct(TimeGMT(), dt);
      // Gold rollover blackout 20:45 - 22:15 UTC
      if(profile.isGold)
      {
         int mins = dt.hour * 60 + dt.min;
         if(mins >= (20 * 60 + 45) && mins <= (22 * 60 + 15))
            return false;
      }
      if(profile.sessionStartUtcHour <= profile.sessionEndUtcHour)
         return (dt.hour >= profile.sessionStartUtcHour && dt.hour <= profile.sessionEndUtcHour);
      return (dt.hour >= profile.sessionStartUtcHour || dt.hour <= profile.sessionEndUtcHour);
   }
};
//+------------------------------------------------------------------+
