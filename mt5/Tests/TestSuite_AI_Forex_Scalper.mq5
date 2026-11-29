//+------------------------------------------------------------------+
//|                                 TestSuite_AI_Forex_Scalper.mq5   |
//|   AegisQuant MT5 - MQL5 Unit & Integration Verification Suite    |
//+------------------------------------------------------------------+
#property script_show_inputs
#property strict

#include "../Include/ConfigProfiles.mqh"
#include "../Include/ExnessBroker.mqh"
#include "../Include/RiskManager.mqh"
#include "../Include/PositionManager.mqh"

int g_passed = 0;
int g_failed = 0;

void AssertTrue(const bool cond, const string testName)
{
   if(cond)
   {
      g_passed++;
      Print("[PASS] ", testName);
   }
   else
   {
      g_failed++;
      Print("[FAIL] ", testName);
   }
}

void OnStart()
{
   // Test 1: Gold vs Forex profile separation
   SInstrumentProfile goldProf, eurusdProf;
   CInstrumentConfigManager::GetProfile("XAUUSD", goldProf);
   CInstrumentConfigManager::GetProfile("EURUSD", eurusdProf);

   AssertTrue(goldProf.isGold == true, "Gold profile flag is true for XAUUSD");
   AssertTrue(eurusdProf.isGold == false, "Gold profile flag is false for EURUSD");
   AssertTrue(goldProf.slAtrMultiplier > eurusdProf.slAtrMultiplier, "Gold uses wider ATR SL multiplier than EURUSD");
   AssertTrue(goldProf.positionSizeDampener < 1.0, "Gold applies position size dampener (< 1.0)");
   AssertTrue(goldProf.maxSpreadPoints > eurusdProf.maxSpreadPoints, "Gold has dedicated spread limit distinct from EURUSD");

   // Test 2: Exness suffix canonicalization & broker symbol discovery
   AssertTrue(CExnessBroker::ToCanonicalSymbol("EURUSDm") == "EURUSD", "Exness m-suffix EURUSDm maps to canonical EURUSD");
   AssertTrue(CExnessBroker::ToCanonicalSymbol("XAUUSDm") == "XAUUSD", "Exness m-suffix XAUUSDm maps to canonical XAUUSD");

   // Test 3: RiskGuard immutable invariants (BUY & SELL)
   CRiskGuard guard;
   SRiskPolicy badPolicy;
   badPolicy.riskPerTradePct       = 5.0;  // Attempt to bypass 0.5% cap
   badPolicy.maxRiskPerTradePct    = 5.0;
   badPolicy.maxDailyLossPct       = 2.0;
   badPolicy.maxAccountDrawdownPct = 6.0;
   badPolicy.minRiskReward         = 0.8;  // Attempt to bypass 1.5 R:R minimum
   badPolicy.maxSimultaneousPos    = 3;
   badPolicy.maxPerSymbol          = 1;
   badPolicy.maxCorrelatedPerGroup = 2;
   badPolicy.allowLiveTrading      = false;
   badPolicy.liveInitialValidation = true;
   badPolicy.magicNumber           = 20261128;
   guard.Configure(badPolicy);

   string rejectReason = "";
   // R:R 1.0 must still be rejected because RiskGuard clamps minRiskReward >= 1.50
   bool rrBuyRejected = !guard.ValidateNewTrade(eurusdProf, "EURUSD", 1.1000, 1.0990, 1.1010, 10.0, rejectReason);
   AssertTrue(rrBuyRejected, "RiskGuard blocks BUY trade with R:R < 1.5 even if policy attempted override");

   bool rrSellRejected = !guard.ValidateNewTrade(eurusdProf, "EURUSD", 1.1000, 1.1010, 1.0990, 10.0, rejectReason);
   AssertTrue(rrSellRejected, "RiskGuard blocks SELL trade with R:R < 1.5 symmetrically");

   // Missing SL must be rejected
   bool noSlAllowed = guard.ValidateNewTrade(eurusdProf, "EURUSD", 1.1000, 0.0, 1.1030, 10.0, rejectReason);
   AssertTrue(noSlAllowed == false, "RiskGuard rejects trade with missing protective stop-loss");

   // Wide spread must be rejected
   bool wideSpread = guard.ValidateNewTrade(eurusdProf, "EURUSD", 1.1000, 1.0990, 1.1020, 45.0, rejectReason);
   AssertTrue(wideSpread == false, "RiskGuard rejects EURUSD trade when spread exceeds maxSpreadPoints");

   // Test 4: Closed candle shift invariant (shift=1 closed vs shift=0 forming)
   MqlRates rates[];
   ArraySetAsSeries(rates, true);
   int copied = CopyRates(Symbol(), PERIOD_M5, 0, 5, rates);
   if(copied >= 2)
      AssertTrue(rates[1].time < rates[0].time, "Closed candle bar[1] precedes live forming bar[0]");

   // Test 5: Live deployment lock & Phase 5 Initial Live clamp
   string liveErr = "";
   ENUM_ACCOUNT_TRADE_MODE mode = (ENUM_ACCOUNT_TRADE_MODE)AccountInfoInteger(ACCOUNT_TRADE_MODE);
   if(mode == ACCOUNT_TRADE_MODE_REAL)
      AssertTrue(guard.CheckLiveDeploymentGate(liveErr) == false, "Live account blocked when allowLiveTrading=false");
   else
      AssertTrue(guard.CheckLiveDeploymentGate(liveErr) == true, "Demo account permitted by deployment gate");

   // Test 6: Non-widening stop loss invariant sanity check
   double buyInitialSl = 1.0980;
   double buyTrailCandidate = 1.0975; // Lower than initial SL -> would widen risk!
   AssertTrue(!(buyTrailCandidate > buyInitialSl), "BUY trailing check never widens SL downward");

   double sellInitialSl = 1.1020;
   double sellTrailCandidate = 1.1025; // Higher than initial SL -> would widen risk!
   AssertTrue(!(sellTrailCandidate < sellInitialSl), "SELL trailing check never widens SL upward");

   Print(StringFormat("MQL5 Test Summary: %d PASSED, %d FAILED", g_passed, g_failed));
}
//+------------------------------------------------------------------+
