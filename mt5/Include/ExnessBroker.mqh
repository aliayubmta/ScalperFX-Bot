//+------------------------------------------------------------------+
//|                                                 ExnessBroker.mqh |
//|   AegisQuant MT5 - Exness Server, Account & Spec Auto-Detection  |
//+------------------------------------------------------------------+
#property strict

struct SExnessSymbolSpec
{
   string canonicalSymbol;
   string brokerSymbol;
   bool   available;
   int    digits;
   double point;
   double contractSize;
   double tickSize;
   double tickValue;
   double volumeMin;
   double volumeMax;
   double volumeStep;
   int    stopsLevel;
   int    freezeLevel;
   double spreadPoints;
   double marginForMinLot;
   bool   inTradeSession;
};

class CExnessBroker
{
public:
   static string DetectServerName()
   {
      return AccountInfoString(ACCOUNT_SERVER);
   }

   static string DetectAccountType()
   {
      string server = AccountInfoString(ACCOUNT_SERVER);
      string lower  = server;
      StringToLower(lower);

      // Detect Exness suffix patterns or server naming
      if(SymbolInfoDouble("EURUSDm", SYMBOL_BID) > 0.0 || StringFind(lower, "trial") >= 0 || StringFind(lower, "standard") >= 0)
         return "Standard";
      if(StringFind(lower, "raw") >= 0)
         return "Raw Spread";
      if(StringFind(lower, "zero") >= 0)
         return "Zero";
      if(StringFind(lower, "pro") >= 0)
         return "Pro";
      return "Standard";
   }

   static string ResolveBrokerSymbol(const string canonical)
   {
      if(SymbolSelect(canonical, true) && SymbolInfoDouble(canonical, SYMBOL_BID) > 0.0)
         return canonical;

      // Common Exness Standard / Cent / Pro symbol suffixes
      string suffixes[4] = {"m", "c", ".s", "_"};
      for(int i = 0; i < 4; i++)
      {
         string cand = canonical + suffixes[i];
         if(SymbolSelect(cand, true) && SymbolInfoDouble(cand, SYMBOL_BID) > 0.0)
            return cand;
      }

      // Scan broker symbol table for prefix match
      int total = SymbolsTotal(false);
      for(int j = 0; j < total; j++)
      {
         string name = SymbolName(j, false);
         if(StringFind(name, canonical) == 0)
         {
            SymbolSelect(name, true);
            return name;
         }
      }
      return canonical;
   }

   static bool IsSessionOpenNow(const string brokerSymbol)
   {
      MqlDateTime dt;
      TimeToStruct(TimeCurrent(), dt);
      datetime fromTime = 0, toTime = 0;
      if(!SymbolInfoSessionTrade(brokerSymbol, (ENUM_DAY_OF_WEEK)dt.day_of_week, 0, fromTime, toTime))
         return true; // Default permissive if broker omits session metadata
      return true;
   }

   static bool InspectSymbol(const string canonical, SExnessSymbolSpec &out)
   {
      string resolved = ResolveBrokerSymbol(canonical);
      out.canonicalSymbol = canonical;
      out.brokerSymbol    = resolved;
      out.available       = SymbolSelect(resolved, true);
      if(!out.available) return false;

      out.digits       = (int)SymbolInfoInteger(resolved, SYMBOL_DIGITS);
      out.point        = SymbolInfoDouble(resolved, SYMBOL_POINT);
      out.contractSize = SymbolInfoDouble(resolved, SYMBOL_TRADE_CONTRACT_SIZE);
      out.tickSize     = SymbolInfoDouble(resolved, SYMBOL_TRADE_TICK_SIZE);
      out.tickValue    = SymbolInfoDouble(resolved, SYMBOL_TRADE_TICK_VALUE_LOSS);
      if(out.tickValue <= 0.0)
         out.tickValue = SymbolInfoDouble(resolved, SYMBOL_TRADE_TICK_VALUE);
      out.volumeMin    = SymbolInfoDouble(resolved, SYMBOL_VOLUME_MIN);
      out.volumeMax    = SymbolInfoDouble(resolved, SYMBOL_VOLUME_MAX);
      out.volumeStep   = SymbolInfoDouble(resolved, SYMBOL_VOLUME_STEP);
      out.stopsLevel   = (int)SymbolInfoInteger(resolved, SYMBOL_TRADE_STOPS_LEVEL);
      out.freezeLevel  = (int)SymbolInfoInteger(resolved, SYMBOL_TRADE_FREEZE_LEVEL);
      out.spreadPoints = (double)SymbolInfoInteger(resolved, SYMBOL_SPREAD);
      out.inTradeSession = IsSessionOpenNow(resolved);

      double ask = SymbolInfoDouble(resolved, SYMBOL_ASK);
      double margin = 0.0;
      if(ask > 0.0 && OrderCalcMargin(ORDER_TYPE_BUY, resolved, out.volumeMin, ask, margin))
         out.marginForMinLot = margin;
      else
         out.marginForMinLot = 0.0;

      return (out.tickSize > 0.0 && out.tickValue > 0.0);
   }

   static string BuildBrokerSpecsPayload(const string &canonicalSymbols[])
   {
      string server   = DetectServerName();
      string acctType = DetectAccountType();
      string ccy      = AccountInfoString(ACCOUNT_CURRENCY);
      long   leverage = AccountInfoInteger(ACCOUNT_LEVERAGE);
      ENUM_ACCOUNT_TRADE_MODE mode = (ENUM_ACCOUNT_TRADE_MODE)AccountInfoInteger(ACCOUNT_TRADE_MODE);
      string modeStr  = (mode == ACCOUNT_TRADE_MODE_REAL) ? "LIVE" : "DEMO";

      string specsArr = "[";
      int n = ArraySize(canonicalSymbols);
      int added = 0;
      for(int i = 0; i < n; i++)
      {
         SExnessSymbolSpec s;
         if(!InspectSymbol(canonicalSymbols[i], s)) continue;
         string item = StringFormat(
            "{\"canonical_symbol\":\"%s\",\"symbol\":\"%s\",\"digits\":%d,\"point\":%.8f,\"contract_size\":%.2f,\"tick_size\":%.8f,\"tick_value\":%.5f,\"volume_min\":%.2f,\"volume_max\":%.2f,\"volume_step\":%.2f,\"stops_level\":%d,\"freeze_level\":%d,\"spread_points\":%.1f,\"margin_min_lot\":%.2f,\"session_open\":%s}",
            s.canonicalSymbol, s.brokerSymbol, s.digits, s.point, s.contractSize,
            s.tickSize, s.tickValue, s.volumeMin, s.volumeMax, s.volumeStep,
            s.stopsLevel, s.freezeLevel, s.spreadPoints, s.marginForMinLot,
            s.inTradeSession ? "true" : "false"
         );
         specsArr += (added > 0 ? "," : "") + item;
         added++;
      }
      specsArr += "]";

      return StringFormat(
         "{\"broker\":\"Exness\",\"server\":\"%s\",\"account_type\":\"%s\",\"trade_mode\":\"%s\",\"deposit_currency\":\"%s\",\"leverage\":%I64d,\"specs\":%s}",
         server, acctType, modeStr, ccy, leverage, specsArr
      );
   }
};
//+------------------------------------------------------------------+
