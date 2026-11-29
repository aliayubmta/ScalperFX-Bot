//+------------------------------------------------------------------+
//|                                             AI_Forex_Scalper.mq5 |
//|     AegisQuant MT5 - Master Autonomous Forex & Gold Scalper      |
//+------------------------------------------------------------------+
#property copyright "AegisQuant Quantitative Systems"
#property version   "1.00"
#property strict

#include <Trade/Trade.mqh>
#include "../Include/ConfigProfiles.mqh"
#include "../Include/ExnessBroker.mqh"
#include "../Include/RiskManager.mqh"
#include "../Include/TechnicalIndicators.mqh"
#include "../Include/PositionManager.mqh"
#include "../Include/TradeExecutor.mqh"

//--- Inputs
input string InpSymbolsCSV           = "EURUSD,GBPUSD,USDJPY,USDCHF,USDCAD,AUDUSD,NZDUSD,XAUUSD";
input string InpPythonBridgeUrl      = "http://127.0.0.1:3000/api";
input string InpBridgeToken          = "";       // Optional MT5_BRIDGE_TOKEN matching .env (never use your MT5 password)
input double InpMinConfidenceScore   = 85.0;
input double InpRiskPerTradePct      = 0.25;
input double InpMaxRiskPerTradePct   = 0.50;
input double InpMaxDailyLossPct      = 2.00;
input double InpMaxDrawdownPct       = 6.00;
input double InpMinRiskReward        = 1.50;
input int    InpMaxPositions         = 3;
input int    InpMaxCorrelatedPerGrp  = 2;
input long   InpMagicNumber          = 20261128;
input int    InpScanIntervalSec       = 15;
input bool   InpAuthorizeLiveTrading  = false;  // MUST remain false for Demo safety
input bool   InpLiveInitialValidation = true;   // Phase 5: enforces 0.10% risk & 1.00% daily cap on live start

//--- Globals
CTrade           g_trade;
CRiskGuard       g_riskGuard;
CTradeManager    g_tradeManager;
CExecutionBridge g_bridge;
string           g_symbols[];
datetime         g_lastScanUtc = 0;

int OnInit()
{
   SRiskPolicy policy;
   policy.riskPerTradePct       = InpRiskPerTradePct;
   policy.maxRiskPerTradePct    = InpMaxRiskPerTradePct;
   policy.maxDailyLossPct       = InpMaxDailyLossPct;
   policy.maxAccountDrawdownPct = InpMaxDrawdownPct;
   policy.minRiskReward         = InpMinRiskReward;
   policy.maxSimultaneousPos    = InpMaxPositions;
   policy.maxPerSymbol          = 1;
   policy.maxCorrelatedPerGroup = InpMaxCorrelatedPerGrp;
   policy.allowLiveTrading      = InpAuthorizeLiveTrading;
   policy.liveInitialValidation = InpLiveInitialValidation;
   policy.magicNumber           = InpMagicNumber;

   string authErr = "";
   g_riskGuard.Configure(policy);
   if(!g_riskGuard.CheckLiveDeploymentGate(authErr))
   {
      Alert("AegisQuant MT5 Blocked: ", authErr);
      return(INIT_FAILED);
   }

   g_tradeManager.SetMagic(InpMagicNumber);
   g_bridge.SetEndpoint(InpPythonBridgeUrl);
   g_bridge.SetAuthToken(InpBridgeToken);

   int count = StringSplit(InpSymbolsCSV, ',', g_symbols);
   for(int i = 0; i < count; i++)
   {
      StringTrimLeft(g_symbols[i]);
      StringTrimRight(g_symbols[i]);
      string resolved = CExnessBroker::ResolveBrokerSymbol(g_symbols[i]);
      SymbolSelect(resolved, true);
   }

   g_tradeManager.ReconcileWithTerminal();
   g_bridge.PushExnessBrokerSpecs(g_symbols);
   EventSetTimer(5);
   Print("Exness AI Scalper initialized (", CExnessBroker::DetectServerName(), " / ", CExnessBroker::DetectAccountType(), ") across ", count, " symbols.");
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   EventKillTimer();
}

void OnTick()
{
   // Continuous tick-level protection: SL/TP/BreakEven/Trailing/Circuit Breakers
   if(!g_riskGuard.CheckAccountCircuitBreakers())
   {
      g_riskGuard.EmergencyCloseAllAndHalt(g_trade, g_riskGuard.GetHaltReason());
      return;
   }
   g_tradeManager.ManageOpenPositions(g_trade);
}

void OnTimer()
{
   g_tradeManager.ManageOpenPositions(g_trade);

   if(!g_riskGuard.CheckAccountCircuitBreakers())
   {
      g_riskGuard.EmergencyCloseAllAndHalt(g_trade, g_riskGuard.GetHaltReason());
      return;
   }

   g_bridge.SendHeartbeat();

   datetime now = TimeGMT();
   if((now - g_lastScanUtc) < InpScanIntervalSec)
      return;
   g_lastScanUtc = now;

   int n = ArraySize(g_symbols);
   for(int i = 0; i < n; i++)
   {
      string sym = g_symbols[i];
      string brokerSym = CExnessBroker::ResolveBrokerSymbol(sym);
      SInstrumentProfile profile;
      if(!CInstrumentConfigManager::GetProfile(sym, profile) || !profile.enabled)
         continue;

      // Sync closed bars for multi-timeframe AI analysis using Exness broker symbol
      g_bridge.PushClosedCandles(brokerSym, PERIOD_M5,  "M5",  180);
      g_bridge.PushClosedCandles(brokerSym, PERIOD_M15, "M15", 120);
      g_bridge.PushClosedCandles(brokerSym, PERIOD_H1,  "H1",  120);
      g_bridge.PushClosedCandles(brokerSym, PERIOD_H4,  "H4",  80);
      g_bridge.PushClosedCandles(brokerSym, PERIOD_D1,  "D1",  60);

      SPythonSignal sig = g_bridge.FetchAISignal(sym);
      g_bridge.ExecuteValidatedSignal(g_trade, g_riskGuard, g_tradeManager, profile, sig, InpMinConfidenceScore);
   }
}

void OnTradeTransaction(const MqlTradeTransaction &trans,
                        const MqlTradeRequest &request,
                        const MqlTradeResult &result)
{
   if(trans.type == TRADE_TRANSACTION_DEAL_ADD)
      g_tradeManager.ReconcileWithTerminal();
}
//+------------------------------------------------------------------+
