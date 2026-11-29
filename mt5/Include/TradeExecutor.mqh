//+------------------------------------------------------------------+
//|                                                TradeExecutor.mqh |
//|   AegisQuant MT5 - Python HTTP Bridge & Reliable Order Execution |
//+------------------------------------------------------------------+
#property strict

#include <Trade/Trade.mqh>
#include "ConfigProfiles.mqh"
#include "ExnessBroker.mqh"
#include "RiskManager.mqh"
#include "PositionManager.mqh"
#include "TechnicalIndicators.mqh"

struct SPythonSignal
{
   bool   validResponse;
   string action;           // "BUY", "SELL", "HOLD"
   double confidenceScore;
   double entryPrice;
   double sl;
   double tp;
   double atr;
   bool   newsBlocked;
};

class CExecutionBridge
{
private:
   string m_baseUrl;
   string m_authToken;
   int    m_timeoutMs;
   bool   m_pythonAvailable;
   datetime m_lastSuccessUtc;

   string ExtractJsonString(const string &json, const string &key)
   {
      string pattern = "\"" + key + "\":";
      int pos = StringFind(json, pattern);
      if(pos < 0) return "";
      int start = pos + StringLen(pattern);
      while(start < StringLen(json) && (StringGetCharacter(json, start) == ' ' || StringGetCharacter(json, start) == '\"'))
         start++;
      int end = start;
      while(end < StringLen(json))
      {
         ushort ch = StringGetCharacter(json, end);
         if(ch == '\"' || ch == ',' || ch == '}') break;
         end++;
      }
      return StringSubstr(json, start, end - start);
   }

   double ExtractJsonDouble(const string &json, const string &key)
   {
      string s = ExtractJsonString(json, key);
      return (s == "") ? 0.0 : StringToDouble(s);
   }

   bool ExtractJsonBool(const string &json, const string &key)
   {
      string s = ExtractJsonString(json, key);
      StringToLower(s);
      return (s == "true");
   }

   bool HttpPost(const string endpoint, const string payload, string &outResponse)
   {
      char data[];
      char result[];
      string headers = "Content-Type: application/json\r\n";
      if(m_authToken != "")
         headers += "X-MT5-Bridge-Token: " + m_authToken + "\r\n";
      string resHeaders = "";
      int len = StringToCharArray(payload, data, 0, WHOLE_ARRAY, CP_UTF8);
      if(len > 0) ArrayResize(data, len - 1);

      ResetLastError();
      int code = WebRequest("POST", m_baseUrl + endpoint, headers, m_timeoutMs, data, result, resHeaders);
      if(code == 200)
      {
         outResponse = CharArrayToString(result, 0, WHOLE_ARRAY, CP_UTF8);
         m_pythonAvailable = true;
         m_lastSuccessUtc = TimeGMT();
         return true;
      }
      m_pythonAvailable = false;
      return false;
   }

   bool HttpGet(const string endpoint, string &outResponse)
   {
      char data[];
      char result[];
      string headers = "";
      if(m_authToken != "")
         headers = "X-MT5-Bridge-Token: " + m_authToken + "\r\n";
      string resHeaders = "";
      ResetLastError();
      int code = WebRequest("GET", m_baseUrl + endpoint, headers, m_timeoutMs, data, result, resHeaders);
      if(code == 200)
      {
         outResponse = CharArrayToString(result, 0, WHOLE_ARRAY, CP_UTF8);
         m_pythonAvailable = true;
         m_lastSuccessUtc = TimeGMT();
         return true;
      }
      m_pythonAvailable = false;
      return false;
   }

public:
   CExecutionBridge(string baseUrl = "http://127.0.0.1:3000/api", int timeoutMs = 2500)
      : m_baseUrl(baseUrl), m_authToken(""), m_timeoutMs(timeoutMs), m_pythonAvailable(false), m_lastSuccessUtc(0) {}

   void SetEndpoint(const string baseUrl) { m_baseUrl = baseUrl; }
   void SetAuthToken(const string token) { m_authToken = token; }
   bool IsPythonAvailable() const { return m_pythonAvailable; }

   bool SendHeartbeat()
   {
      string payload = StringFormat(
         "{\"broker\":\"Exness\",\"server\":\"%s\",\"account_type\":\"%s\",\"balance\":%.2f,\"equity\":%.2f,\"margin_used\":%.2f,\"free_margin\":%.2f,\"leverage\":%d,\"currency\":\"%s\"}",
         CExnessBroker::DetectServerName(),
         CExnessBroker::DetectAccountType(),
         AccountInfoDouble(ACCOUNT_BALANCE),
         AccountInfoDouble(ACCOUNT_EQUITY),
         AccountInfoDouble(ACCOUNT_MARGIN),
         AccountInfoDouble(ACCOUNT_MARGIN_FREE),
         (int)AccountInfoInteger(ACCOUNT_LEVERAGE),
         AccountInfoString(ACCOUNT_CURRENCY)
      );
      string resp;
      return HttpPost("/mt5/heartbeat", payload, resp);
   }

   bool PushExnessBrokerSpecs(const string &canonicalSymbols[])
   {
      string payload = CExnessBroker::BuildBrokerSpecsPayload(canonicalSymbols);
      string resp;
      return HttpPost("/mt5/broker-specs", payload, resp);
   }

   bool PushClosedCandles(const string symbol, ENUM_TIMEFRAMES tf, const string tfName, const int count = 120)
   {
      MqlRates rates[];
      ArraySetAsSeries(rates, false);
      int copied = CopyRates(symbol, tf, 0, count, rates);
      if(copied <= 10) return false;

      double spreadPts = (double)SymbolInfoInteger(symbol, SYMBOL_SPREAD);
      int digits = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
      string candlesJson = "[";
      for(int i = 0; i < copied; i++)
      {
         MqlDateTime dt;
         TimeToStruct(rates[i].time, dt);
         string iso = StringFormat("%04d-%02d-%02dT%02d:%02d:%02dZ", dt.year, dt.mon, dt.day, dt.hour, dt.min, dt.sec);
         string bar = StringFormat(
            "{\"time\":\"%s\",\"open\":%.*f,\"high\":%.*f,\"low\":%.*f,\"close\":%.*f,\"volume\":%I64d}",
            iso, digits, rates[i].open, digits, rates[i].high, digits, rates[i].low, digits, rates[i].close, rates[i].tick_volume
         );
         candlesJson += (i > 0 ? "," : "") + bar;
      }
      candlesJson += "]";

      string payload = StringFormat(
         "{\"symbol\":\"%s\",\"timeframe\":\"%s\",\"spread_points\":%.1f,\"candles\":%s}",
         symbol, tfName, spreadPts, candlesJson
      );
      string resp;
      return HttpPost("/mt5/candles", payload, resp);
   }

   SPythonSignal FetchAISignal(const string symbol)
   {
      SPythonSignal sig;
      sig.validResponse   = false;
      sig.action          = "HOLD";
      sig.confidenceScore = 0.0;
      sig.entryPrice      = 0.0;
      sig.sl              = 0.0;
      sig.tp              = 0.0;
      sig.atr             = 0.0;
      sig.newsBlocked     = false;

      string resp;
      if(!HttpGet("/mt5/signal?symbol=" + symbol, resp))
         return sig;

      sig.validResponse   = true;
      sig.action          = ExtractJsonString(resp, "action");
      sig.confidenceScore = ExtractJsonDouble(resp, "confidence_score");
      sig.entryPrice      = ExtractJsonDouble(resp, "entry_price");
      sig.sl              = ExtractJsonDouble(resp, "sl");
      sig.tp              = ExtractJsonDouble(resp, "tp");
      sig.atr             = ExtractJsonDouble(resp, "atr");
      sig.newsBlocked     = ExtractJsonBool(resp, "news_blocked");
      return sig;
   }

   void ReportExecution(const string symbol, const string message, const ulong ticket, const double fillPrice, const double slippagePts)
   {
      string payload = StringFormat(
         "{\"symbol\":\"%s\",\"message\":\"%s\",\"ticket\":%I64u,\"fill_price\":%.5f,\"slippage_points\":%.1f}",
         symbol, message, ticket, fillPrice, slippagePts
      );
      string resp;
      HttpPost("/mt5/execution-report", payload, resp);
   }

   bool ExecuteValidatedSignal(CTrade &trade,
                               CRiskGuard &riskGuard,
                               CTradeManager &tradeManager,
                               const SInstrumentProfile &profile,
                               const SPythonSignal &sig,
                               const double minConfidenceScore)
   {
      // Fail-safe: if Python API is unreachable, enforce strict hold on Gold and fail-safe guard
      if(!sig.validResponse)
      {
         if(profile.isGold) return false;
         return false;
      }

      if(sig.action != "BUY" && sig.action != "SELL")
         return false;

      if(sig.newsBlocked || sig.confidenceScore < minConfidenceScore)
         return false;

      if(!CInstrumentConfigManager::IsWithinTradingSession(profile))
         return false;

      double localAtr = 0.0;
      if(!CTechnicalGuard::PassesLocalVolatilityFilter(profile, localAtr))
         return false;

      if(!CTechnicalGuard::IsFailSafeTrendAligned(profile.symbol, sig.action))
         return false;

      string brokerSym = CExnessBroker::ResolveBrokerSymbol(profile.symbol);
      double spreadPts = (double)SymbolInfoInteger(brokerSym, SYMBOL_SPREAD);
      int digits       = (int)SymbolInfoInteger(brokerSym, SYMBOL_DIGITS);
      double ask       = SymbolInfoDouble(brokerSym, SYMBOL_ASK);
      double bid       = SymbolInfoDouble(brokerSym, SYMBOL_BID);
      double liveEntry = (sig.action == "BUY") ? ask : bid;

      double slDist = MathAbs(sig.entryPrice - sig.sl);
      if(slDist <= 0.0) slDist = localAtr * profile.slAtrMultiplier;
      double tpDist = slDist * profile.tpRrRatio;

      double finalSl = NormalizeDouble((sig.action == "BUY") ? (liveEntry - slDist) : (liveEntry + slDist), digits);
      double finalTp = NormalizeDouble((sig.action == "BUY") ? (liveEntry + tpDist) : (liveEntry - tpDist), digits);

      // Independent MQL5 RiskGuard final authority check
      string rejectReason = "";
      if(!riskGuard.ValidateNewTrade(profile, brokerSym, liveEntry, finalSl, finalTp, spreadPts, rejectReason))
      {
         Print("[RISK_GUARD_BLOCK] ", brokerSym, ": ", rejectReason);
         return false;
      }

      string lotReason = "";
      ENUM_ORDER_TYPE orderType = (sig.action == "BUY") ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
      double lots = riskGuard.CalculateEquityLotSize(profile, brokerSym, orderType, liveEntry, finalSl, lotReason);
      if(lots <= 0.0)
      {
         Print("[SIZING_BLOCK] ", brokerSym, ": ", lotReason);
         return false;
      }

      trade.SetExpertMagicNumber(riskGuard.GetMagicNumber());
      trade.SetDeviationInPoints(profile.maxSlippagePoints);
      trade.SetTypeFilling(ORDER_FILLING_IOC);

      string comment = StringFormat("AegisExness|S%.0f", sig.confidenceScore);
      bool ok = (sig.action == "BUY")
         ? trade.Buy(lots, brokerSym, liveEntry, finalSl, finalTp, comment)
         : trade.Sell(lots, brokerSym, liveEntry, finalSl, finalTp, comment);

      if(ok && trade.ResultRetcode() == TRADE_RETCODE_DONE)
      {
         ulong orderTicket = trade.ResultOrder();
         double fillPrice  = trade.ResultPrice();
         double point      = SymbolInfoDouble(brokerSym, SYMBOL_POINT);
         double slipPts    = (point > 0.0) ? MathAbs(fillPrice - liveEntry) / point : 0.0;
         tradeManager.RegisterPosition(orderTicket, brokerSym, finalSl, localAtr);
         ReportExecution(profile.symbol, "FILLED_" + sig.action, orderTicket, fillPrice, slipPts);
         return true;
      }

      Print("[EXECUTION_ERROR] ", profile.symbol, " Retcode=", trade.ResultRetcode(), " ", trade.ResultRetcodeDescription());
      return false;
   }
};
//+------------------------------------------------------------------+
