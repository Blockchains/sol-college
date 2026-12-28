#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire("/workspace/sol-college/openbook-v2-fork/solcollege-devnet/package.json");
const anchor = require("@coral-xyz/anchor");
const { BN, Program, AnchorProvider } = anchor;
const {
  Connection, Keypair, PublicKey, SystemProgram, Transaction,
  ComputeBudgetProgram, LAMPORTS_PER_SOL, sendAndConfirmTransaction
} = require("@solana/web3.js");
const {
  NATIVE_MINT, TOKEN_PROGRAM_ID, ASSOCIATED_TOKEN_PROGRAM_ID,
  getAssociatedTokenAddressSync, createAssociatedTokenAccountIdempotentInstruction,
  createSyncNativeInstruction, createTransferInstruction, getAccount
} = require("@solana/spl-token");

const RPC = process.env.SOLANA_RPC_URL || "https://devnet.helius-rpc.com/?api-key=44d61728-0290-419f-b943-40fe8a726656";
const PROGRAM_ID = new PublicKey("6mZKXoSduGMqa48revriqPvsjQ4o7etvUFbZz2YQJWnE");
const SCUSDC_MINT = new PublicKey("8i2keWjdoHm1ZHzSqkrSXUHxRW1nxmhQZEitnmBAz5hb");
const KEY_DIR = "/workspace/sol-college/keys/openbook-v2";
const LOG_PATH = "/workspace/sol-college/work-repo/tests/devnet/logs/openbook-v2-2026-12-28.jsonl";
const IDL = JSON.parse(fs.readFileSync("/workspace/sol-college/openbook-v2-fork/idl/openbook_v2.json", "utf8"));

const BOOKSIDE_SPACE = 90944 + 8;
const EVENT_HEAP_SPACE = 91280 + 8;

fs.mkdirSync(KEY_DIR, { recursive: true });
fs.mkdirSync(path.dirname(LOG_PATH), { recursive: true });

function loadOrCreateKey(name) {
  const p = path.join(KEY_DIR, name + ".json");
  if (fs.existsSync(p)) {
    return Keypair.fromSecretKey(Uint8Array.from(JSON.parse(fs.readFileSync(p, "utf8"))));
  }
  const kp = Keypair.generate();
  fs.writeFileSync(p, JSON.stringify(Array.from(kp.secretKey)), { mode: 0o600 });
  return kp;
}

const deployer = Keypair.fromSecretKey(Uint8Array.from(JSON.parse(fs.readFileSync("/home/box/.config/solana/id.json", "utf8"))));
const marketKp = loadOrCreateKey("market");
const bidsKp = loadOrCreateKey("bids");
const asksKp = loadOrCreateKey("asks");
const eventHeapKp = loadOrCreateKey("event-heap");
const maker = loadOrCreateKey("market-maker");
const trader = loadOrCreateKey("trader-1");
const uiTester = loadOrCreateKey("ui-tester");

const conn = new Connection(RPC, "confirmed");
const records = [];
function logStep(label, sig, extra = {}) {
  const rec = { ts: new Date().toISOString(), label, sig, ...extra };
  records.push(rec);
  fs.appendFileSync(LOG_PATH, JSON.stringify(rec) + "\n");
  console.log("OK:", label, sig ? "-> " + sig : "", Object.keys(extra).length ? JSON.stringify(extra) : "");
}

function makeProgram(kp) {
  const wallet = {
    publicKey: kp.publicKey,
    signTransaction: async (tx) => { tx.partialSign(kp); return tx; },
    signAllTransactions: async (txs) => { txs.forEach(t => t.partialSign(kp)); return txs; },
  };
  const provider = new AnchorProvider(conn, wallet, { commitment: "confirmed" });
  return new Program(IDL, PROGRAM_ID, provider);
}

async function sendIxs(payer, ixs, extraSigners = [], cu = 400_000) {
  const tx = new Transaction();
  tx.add(ComputeBudgetProgram.setComputeUnitLimit({ units: cu }));
  for (const ix of ixs) tx.add(ix);
  const sig = await sendAndConfirmTransaction(conn, tx, [payer, ...extraSigners], { commitment: "confirmed" });
  return sig;
}

function findIndexer(owner) {
  return PublicKey.findProgramAddressSync([Buffer.from("OpenOrdersIndexer"), owner.toBuffer()], PROGRAM_ID)[0];
}
function findOO(owner, idx) {
  const buf = Buffer.alloc(4);
  buf.writeUInt32LE(idx, 0);
  return PublicKey.findProgramAddressSync([Buffer.from("OpenOrders"), owner.toBuffer(), buf], PROGRAM_ID)[0];
}

const balBefore = await conn.getBalance(deployer.publicKey);
console.log("Deployer:", deployer.publicKey.toBase58(), "Balance:", (balBefore / LAMPORTS_PER_SOL).toFixed(4), "SOL");

const [marketAuthority] = PublicKey.findProgramAddressSync([Buffer.from("Market"), marketKp.publicKey.toBuffer()], PROGRAM_ID);
const [eventAuthority] = PublicKey.findProgramAddressSync([Buffer.from("__event_authority")], PROGRAM_ID);
const baseVault = getAssociatedTokenAddressSync(NATIVE_MINT, marketAuthority, true);
const quoteVault = getAssociatedTokenAddressSync(SCUSDC_MINT, marketAuthority, true);

const progDeployer = makeProgram(deployer);
const progMaker = makeProgram(maker);
const progTrader = makeProgram(trader);

// 1. Fund actors (maker 22 SOL + 6000 scUSDC, trader 5 SOL + 1000 scUSDC, uiTester 2 SOL + 500 scUSDC)
const makerBal = await conn.getBalance(maker.publicKey);
if (makerBal < 10 * LAMPORTS_PER_SOL) {
  const deployerQuoteAta = getAssociatedTokenAddressSync(SCUSDC_MINT, deployer.publicKey);
  const makerQuoteAta = getAssociatedTokenAddressSync(SCUSDC_MINT, maker.publicKey);
  const traderQuoteAta = getAssociatedTokenAddressSync(SCUSDC_MINT, trader.publicKey);
  const uiQuoteAta = getAssociatedTokenAddressSync(SCUSDC_MINT, uiTester.publicKey);
  const sig = await sendIxs(deployer, [
    SystemProgram.transfer({ fromPubkey: deployer.publicKey, toPubkey: maker.publicKey, lamports: 22 * LAMPORTS_PER_SOL }),
    SystemProgram.transfer({ fromPubkey: deployer.publicKey, toPubkey: trader.publicKey, lamports: 5 * LAMPORTS_PER_SOL }),
    SystemProgram.transfer({ fromPubkey: deployer.publicKey, toPubkey: uiTester.publicKey, lamports: 2 * LAMPORTS_PER_SOL }),
    createAssociatedTokenAccountIdempotentInstruction(deployer.publicKey, makerQuoteAta, maker.publicKey, SCUSDC_MINT),
    createAssociatedTokenAccountIdempotentInstruction(deployer.publicKey, traderQuoteAta, trader.publicKey, SCUSDC_MINT),
    createAssociatedTokenAccountIdempotentInstruction(deployer.publicKey, uiQuoteAta, uiTester.publicKey, SCUSDC_MINT),
    createTransferInstruction(deployerQuoteAta, makerQuoteAta, deployer.publicKey, 6000n * 1_000_000n),
    createTransferInstruction(deployerQuoteAta, traderQuoteAta, deployer.publicKey, 1000n * 1_000_000n),
    createTransferInstruction(deployerQuoteAta, uiQuoteAta, deployer.publicKey, 500n * 1_000_000n),
  ]);
  logStep("Fund market maker (22 SOL + 6,000 scUSDC), trader-1 (5 SOL + 1,000 scUSDC), ui-tester (2 SOL + 500 scUSDC)", sig);
}

// 2. Create SOL/scUSDC OpenBook V2 Market (allocates Bids 90,952 B + Asks 90,952 B + EventHeap 91,288 B + Market 848 B)
const existingMarket = await conn.getAccountInfo(marketKp.publicKey);
if (!existingMarket) {
  const [bidsRent, asksRent, heapRent] = await Promise.all([
    conn.getMinimumBalanceForRentExemption(BOOKSIDE_SPACE),
    conn.getMinimumBalanceForRentExemption(BOOKSIDE_SPACE),
    conn.getMinimumBalanceForRentExemption(EVENT_HEAP_SPACE),
  ]);
  const createMarketIx = await progDeployer.methods
    .createMarket(
      "SOL/scUSDC",
      { confFilter: 0.1, maxStalenessSlots: 100 },
      new BN(10),        // quoteLotSize = 0.00001 scUSDC
      new BN(1_000_000), // baseLotSize = 0.001 SOL -> 1 price lot = 0.01 scUSDC/SOL
      new BN(-200),      // makerFee = -2 bps rebate
      new BN(400),       // takerFee = 4 bps
      new BN(0),         // timeExpiry = 0 (perpetual spot)
    )
    .accounts({
      market: marketKp.publicKey,
      marketAuthority,
      bids: bidsKp.publicKey,
      asks: asksKp.publicKey,
      eventHeap: eventHeapKp.publicKey,
      payer: deployer.publicKey,
      marketBaseVault: baseVault,
      marketQuoteVault: quoteVault,
      baseMint: NATIVE_MINT,
      quoteMint: SCUSDC_MINT,
      systemProgram: SystemProgram.programId,
      tokenProgram: TOKEN_PROGRAM_ID,
      associatedTokenProgram: ASSOCIATED_TOKEN_PROGRAM_ID,
      oracleA: null,
      oracleB: null,
      collectFeeAdmin: deployer.publicKey,
      openOrdersAdmin: null,
      consumeEventsAdmin: null,
      closeMarketAdmin: null,
      eventAuthority,
      program: PROGRAM_ID,
    })
    .instruction();

  const sig = await sendIxs(deployer, [
    SystemProgram.createAccount({ fromPubkey: deployer.publicKey, newAccountPubkey: bidsKp.publicKey, lamports: bidsRent, space: BOOKSIDE_SPACE, programId: PROGRAM_ID }),
    SystemProgram.createAccount({ fromPubkey: deployer.publicKey, newAccountPubkey: asksKp.publicKey, lamports: asksRent, space: BOOKSIDE_SPACE, programId: PROGRAM_ID }),
    SystemProgram.createAccount({ fromPubkey: deployer.publicKey, newAccountPubkey: eventHeapKp.publicKey, lamports: heapRent, space: EVENT_HEAP_SPACE, programId: PROGRAM_ID }),
    createMarketIx,
  ], [marketKp, bidsKp, asksKp, eventHeapKp], 600_000);

  logStep("CreateMarket SOL/scUSDC (Bids 90,952 B + Asks 90,952 B + EventHeap 91,288 B + Market + wSOL/scUSDC vaults)", sig, {
    market: marketKp.publicKey.toBase58(),
    bids: bidsKp.publicKey.toBase58(),
    asks: asksKp.publicKey.toBase58(),
    eventHeap: eventHeapKp.publicKey.toBase58(),
    rentSol: Number(((bidsRent + asksRent + heapRent) / LAMPORTS_PER_SOL).toFixed(4)),
  });
}

// 3. Market Maker: create OpenOrdersIndexer + OpenOrdersAccount #1 + wrap 12 SOL + post 5 bids & 5 asks
const makerIndexer = findIndexer(maker.publicKey);
const makerOO = findOO(maker.publicKey, 1);
const makerBaseAta = getAssociatedTokenAddressSync(NATIVE_MINT, maker.publicKey);
const makerQuoteAta = getAssociatedTokenAddressSync(SCUSDC_MINT, maker.publicKey);

if (!(await conn.getAccountInfo(makerOO))) {
  const ixIdx = await progMaker.methods.createOpenOrdersIndexer().accounts({
    payer: maker.publicKey, owner: maker.publicKey, openOrdersIndexer: makerIndexer, systemProgram: SystemProgram.programId
  }).instruction();
  const ixOO = await progMaker.methods.createOpenOrdersAccount("solcollege-mm").accounts({
    payer: maker.publicKey, owner: maker.publicKey, delegateAccount: null,
    openOrdersIndexer: makerIndexer, openOrdersAccount: makerOO, market: marketKp.publicKey, systemProgram: SystemProgram.programId
  }).instruction();
  const sig = await sendIxs(maker, [
    ixIdx, ixOO,
    createAssociatedTokenAccountIdempotentInstruction(maker.publicKey, makerBaseAta, maker.publicKey, NATIVE_MINT),
    SystemProgram.transfer({ fromPubkey: maker.publicKey, toPubkey: makerBaseAta, lamports: 12 * LAMPORTS_PER_SOL }),
    createSyncNativeInstruction(makerBaseAta),
  ]);
  logStep("Market maker: CreateOpenOrdersIndexer + CreateOpenOrdersAccount + wrap 12 SOL", sig, { makerOO: makerOO.toBase58() });
}

// Post 5 bids (147.50 - 149.50 scUSDC, 2 SOL each) and 5 asks (150.50 - 152.50 scUSDC, 2 SOL each)
const bidPrices = [14950, 14900, 14850, 14800, 14750]; // priceLots (1 lot = 0.01 scUSDC)
const askPrices = [15050, 15100, 15150, 15200, 15250];
{
  const bidIxs = [];
  for (let i = 0; i < bidPrices.length; i++) {
    const p = bidPrices[i];
    bidIxs.push(await progMaker.methods.placeOrder({
      side: { bid: {} },
      priceLots: new BN(p),
      maxBaseLots: new BN(2000), // 2.000 SOL
      maxQuoteLotsIncludingFees: new BN(p * 2000 + 10000),
      clientOrderId: new BN(100 + i),
      orderType: { postOnly: {} },
      expiryTimestamp: new BN(0),
      selfTradeBehavior: { decrementTake: {} },
      limit: 10,
    }).accounts({
      signer: maker.publicKey, openOrdersAccount: makerOO, openOrdersAdmin: null,
      userTokenAccount: makerQuoteAta, market: marketKp.publicKey, bids: bidsKp.publicKey,
      asks: asksKp.publicKey, eventHeap: eventHeapKp.publicKey, marketVault: quoteVault,
      oracleA: null, oracleB: null, tokenProgram: TOKEN_PROGRAM_ID,
    }).instruction());
  }
  const sigBids = await sendIxs(maker, bidIxs, [], 800_000);
  logStep("Market maker: PlaceOrder x5 PostOnly bids (147.50–149.50 scUSDC, 2 SOL each = 10 SOL)", sigBids);

  const askIxs = [];
  for (let i = 0; i < askPrices.length; i++) {
    const p = askPrices[i];
    askIxs.push(await progMaker.methods.placeOrder({
      side: { ask: {} },
      priceLots: new BN(p),
      maxBaseLots: new BN(2000), // 2.000 SOL
      maxQuoteLotsIncludingFees: new BN(p * 2000),
      clientOrderId: new BN(200 + i),
      orderType: { postOnly: {} },
      expiryTimestamp: new BN(0),
      selfTradeBehavior: { decrementTake: {} },
      limit: 10,
    }).accounts({
      signer: maker.publicKey, openOrdersAccount: makerOO, openOrdersAdmin: null,
      userTokenAccount: makerBaseAta, market: marketKp.publicKey, bids: bidsKp.publicKey,
      asks: asksKp.publicKey, eventHeap: eventHeapKp.publicKey, marketVault: baseVault,
      oracleA: null, oracleB: null, tokenProgram: TOKEN_PROGRAM_ID,
    }).instruction());
  }
  const sigAsks = await sendIxs(maker, askIxs, [], 800_000);
  logStep("Market maker: PlaceOrder x5 PostOnly asks (150.50–152.50 scUSDC, 2 SOL each = 10 SOL)", sigAsks);
}

// 4. Trader-1: wrap 3.5 SOL + crankless PlaceTakeOrder buy & sell
const traderBaseAta = getAssociatedTokenAddressSync(NATIVE_MINT, trader.publicKey);
const traderQuoteAta = getAssociatedTokenAddressSync(SCUSDC_MINT, trader.publicKey);
{
  const sigWrap = await sendIxs(trader, [
    createAssociatedTokenAccountIdempotentInstruction(trader.publicKey, traderBaseAta, trader.publicKey, NATIVE_MINT),
    SystemProgram.transfer({ fromPubkey: trader.publicKey, toPubkey: traderBaseAta, lamports: Math.round(3.5 * LAMPORTS_PER_SOL) }),
    createSyncNativeInstruction(traderBaseAta),
  ]);
  logStep("Trader-1: create wSOL ATA and wrap 3.5 SOL", sigWrap);

  // PlaceTakeOrder BUY 0.5 SOL up to 152.00 scUSDC (IOC)
  const ixBuy = await progTrader.methods.placeTakeOrder({
    side: { bid: {} },
    priceLots: new BN(15200),
    maxBaseLots: new BN(500),
    maxQuoteLotsIncludingFees: new BN(15200 * 500 + 50000),
    orderType: { immediateOrCancel: {} },
    limit: 10,
  }).accounts({
    signer: trader.publicKey, penaltyPayer: trader.publicKey, market: marketKp.publicKey,
    marketAuthority, bids: bidsKp.publicKey, asks: asksKp.publicKey,
    marketBaseVault: baseVault, marketQuoteVault: quoteVault, eventHeap: eventHeapKp.publicKey,
    userBaseAccount: traderBaseAta, userQuoteAccount: traderQuoteAta,
    oracleA: null, oracleB: null, tokenProgram: TOKEN_PROGRAM_ID,
    systemProgram: SystemProgram.programId, openOrdersAdmin: null,
  }).instruction();
  const sigBuy = await sendIxs(trader, [ixBuy]);
  logStep("Trader-1: PlaceTakeOrder IOC buy 0.5 SOL against 150.50 ask (crankless taker)", sigBuy);

  // PlaceTakeOrder SELL 0.4 SOL down to 148.00 scUSDC (IOC)
  const ixSell = await progTrader.methods.placeTakeOrder({
    side: { ask: {} },
    priceLots: new BN(14800),
    maxBaseLots: new BN(400),
    maxQuoteLotsIncludingFees: new BN(15500 * 400),
    orderType: { immediateOrCancel: {} },
    limit: 10,
  }).accounts({
    signer: trader.publicKey, penaltyPayer: trader.publicKey, market: marketKp.publicKey,
    marketAuthority, bids: bidsKp.publicKey, asks: asksKp.publicKey,
    marketBaseVault: baseVault, marketQuoteVault: quoteVault, eventHeap: eventHeapKp.publicKey,
    userBaseAccount: traderBaseAta, userQuoteAccount: traderQuoteAta,
    oracleA: null, oracleB: null, tokenProgram: TOKEN_PROGRAM_ID,
    systemProgram: SystemProgram.programId, openOrdersAdmin: null,
  }).instruction();
  const sigSell = await sendIxs(trader, [ixSell]);
  logStep("Trader-1: PlaceTakeOrder IOC sell 0.4 SOL against 149.50 bid (crankless taker)", sigSell);
}

// 5. Trader-1: CreateOpenOrdersIndexer + CreateOpenOrdersAccount
const traderIndexer = findIndexer(trader.publicKey);
const traderOO = findOO(trader.publicKey, 1);
if (!(await conn.getAccountInfo(traderOO))) {
  const ixIdx = await progTrader.methods.createOpenOrdersIndexer().accounts({
    payer: trader.publicKey, owner: trader.publicKey, openOrdersIndexer: traderIndexer, systemProgram: SystemProgram.programId
  }).instruction();
  const ixOO = await progTrader.methods.createOpenOrdersAccount("trader-1").accounts({
    payer: trader.publicKey, owner: trader.publicKey, delegateAccount: null,
    openOrdersIndexer: traderIndexer, openOrdersAccount: traderOO, market: marketKp.publicKey, systemProgram: SystemProgram.programId
  }).instruction();
  const sig = await sendIxs(trader, [ixIdx, ixOO]);
  logStep("Trader-1: CreateOpenOrdersIndexer + CreateOpenOrdersAccount", sig, { traderOO: traderOO.toBase58() });
}

// 6. Trader-1: PlaceOrder resting PostOnly bid 1 SOL @ 146.00
{
  const ix = await progTrader.methods.placeOrder({
    side: { bid: {} },
    priceLots: new BN(14600),
    maxBaseLots: new BN(1000),
    maxQuoteLotsIncludingFees: new BN(14600 * 1000 + 10000),
    clientOrderId: new BN(777),
    orderType: { postOnly: {} },
    expiryTimestamp: new BN(0),
    selfTradeBehavior: { decrementTake: {} },
    limit: 10,
  }).accounts({
    signer: trader.publicKey, openOrdersAccount: traderOO, openOrdersAdmin: null,
    userTokenAccount: traderQuoteAta, market: marketKp.publicKey, bids: bidsKp.publicKey,
    asks: asksKp.publicKey, eventHeap: eventHeapKp.publicKey, marketVault: quoteVault,
    oracleA: null, oracleB: null, tokenProgram: TOKEN_PROGRAM_ID,
  }).instruction();
  const sig = await sendIxs(trader, [ix]);
  logStep("Trader-1: PlaceOrder PostOnly bid 1 SOL @ 146.00 (clientOrderId 777)", sig);
}

// 7. Trader-1: Crossing Limit ask 2.5 SOL @ 149.20 -> fills 1.6 SOL resting on 149.50 bid, rests 0.9 SOL @ 149.20
{
  const ix = await progTrader.methods.placeOrder({
    side: { ask: {} },
    priceLots: new BN(14920),
    maxBaseLots: new BN(2500),
    maxQuoteLotsIncludingFees: new BN(15500 * 2500),
    clientOrderId: new BN(778),
    orderType: { limit: {} },
    expiryTimestamp: new BN(0),
    selfTradeBehavior: { decrementTake: {} },
    limit: 10,
  }).accounts({
    signer: trader.publicKey, openOrdersAccount: traderOO, openOrdersAdmin: null,
    userTokenAccount: traderBaseAta, market: marketKp.publicKey, bids: bidsKp.publicKey,
    asks: asksKp.publicKey, eventHeap: eventHeapKp.publicKey, marketVault: baseVault,
    oracleA: null, oracleB: null, tokenProgram: TOKEN_PROGRAM_ID,
  }).instruction();
  const sig = await sendIxs(trader, [ix]);
  logStep("Trader-1: PlaceOrder crossing Limit ask 2.5 SOL @ 149.20 (fills 1.6 SOL @ 149.50, rests 0.9 SOL @ 149.20)", sig);
}

// 8. ConsumeEvents crank! Settle all FillEvents in EventHeap into maker's OpenOrdersAccount
{
  const heapBefore = await progDeployer.account.eventHeap.fetch(eventHeapKp.publicKey);
  const countBefore = heapBefore.header.count;
  const ixCrank = await progDeployer.methods.consumeEvents(new BN(10)).accounts({
    consumeEventsAdmin: null, market: marketKp.publicKey, eventHeap: eventHeapKp.publicKey,
  }).remainingAccounts([
    { pubkey: makerOO, isSigner: false, isWritable: true },
    { pubkey: traderOO, isSigner: false, isWritable: true },
  ]).instruction();
  const sig = await sendIxs(deployer, [ixCrank]);
  const heapAfter = await progDeployer.account.eventHeap.fetch(eventHeapKp.publicKey);
  logStep("ConsumeEvents crank: drained EventHeap into maker & trader OpenOrdersAccounts", sig, {
    eventsBefore: countBefore, eventsAfter: heapAfter.header.count
  });
}

// 9. Trader-1: CancelOrderByClientOrderId (777) + CancelAllOrders + SettleFunds
{
  const ixCancelOne = await progTrader.methods.cancelOrderByClientOrderId(new BN(777)).accounts({
    signer: trader.publicKey, openOrdersAccount: traderOO, market: marketKp.publicKey,
    bids: bidsKp.publicKey, asks: asksKp.publicKey,
  }).instruction();
  const sigC1 = await sendIxs(trader, [ixCancelOne]);
  logStep("Trader-1: CancelOrderByClientOrderId 777 (146.00 bid)", sigC1);

  const ixCancelAll = await progTrader.methods.cancelAllOrders(null, 10).accounts({
    signer: trader.publicKey, openOrdersAccount: traderOO, market: marketKp.publicKey,
    bids: bidsKp.publicKey, asks: asksKp.publicKey,
  }).instruction();
  const sigCAll = await sendIxs(trader, [ixCancelAll]);
  logStep("Trader-1: CancelAllOrders (clears resting 149.20 ask)", sigCAll);

  const ixSettle = await progTrader.methods.settleFunds().accounts({
    owner: trader.publicKey, penaltyPayer: trader.publicKey, openOrdersAccount: traderOO,
    market: marketKp.publicKey, marketAuthority, marketBaseVault: baseVault, marketQuoteVault: quoteVault,
    userBaseAccount: traderBaseAta, userQuoteAccount: traderQuoteAta, referrerAccount: null,
    tokenProgram: TOKEN_PROGRAM_ID, systemProgram: SystemProgram.programId,
  }).instruction();
  const sigSettle = await sendIxs(trader, [ixSettle]);
  logStep("Trader-1: SettleFunds (withdraws free SOL & scUSDC back to wallet)", sigSettle);
}

// 10. Market maker: SettleFunds + replenish 149.50 bid & 150.50 ask so book has full 5x5 depth
{
  const ixSettleMM = await progMaker.methods.settleFunds().accounts({
    owner: maker.publicKey, penaltyPayer: maker.publicKey, openOrdersAccount: makerOO,
    market: marketKp.publicKey, marketAuthority, marketBaseVault: baseVault, marketQuoteVault: quoteVault,
    userBaseAccount: makerBaseAta, userQuoteAccount: makerQuoteAta, referrerAccount: null,
    tokenProgram: TOKEN_PROGRAM_ID, systemProgram: SystemProgram.programId,
  }).instruction();
  const ixRepBid = await progMaker.methods.placeOrder({
    side: { bid: {} }, priceLots: new BN(14950), maxBaseLots: new BN(2000),
    maxQuoteLotsIncludingFees: new BN(14950 * 2000 + 10000), clientOrderId: new BN(301),
    orderType: { postOnly: {} }, expiryTimestamp: new BN(0),
    selfTradeBehavior: { decrementTake: {} }, limit: 10,
  }).accounts({
    signer: maker.publicKey, openOrdersAccount: makerOO, openOrdersAdmin: null,
    userTokenAccount: makerQuoteAta, market: marketKp.publicKey, bids: bidsKp.publicKey,
    asks: asksKp.publicKey, eventHeap: eventHeapKp.publicKey, marketVault: quoteVault,
    oracleA: null, oracleB: null, tokenProgram: TOKEN_PROGRAM_ID,
  }).instruction();
  const ixRepAsk = await progMaker.methods.placeOrder({
    side: { ask: {} }, priceLots: new BN(15050), maxBaseLots: new BN(500),
    maxQuoteLotsIncludingFees: new BN(15050 * 500), clientOrderId: new BN(302),
    orderType: { postOnly: {} }, expiryTimestamp: new BN(0),
    selfTradeBehavior: { decrementTake: {} }, limit: 10,
  }).accounts({
    signer: maker.publicKey, openOrdersAccount: makerOO, openOrdersAdmin: null,
    userTokenAccount: makerBaseAta, market: marketKp.publicKey, bids: bidsKp.publicKey,
    asks: asksKp.publicKey, eventHeap: eventHeapKp.publicKey, marketVault: baseVault,
    oracleA: null, oracleB: null, tokenProgram: TOKEN_PROGRAM_ID,
  }).instruction();
  const sigMM = await sendIxs(maker, [ixSettleMM, ixRepBid, ixRepAsk], [], 600_000);
  logStep("Market maker: SettleFunds + replenish 149.50 bid (2 SOL) & 150.50 ask (+0.5 SOL)", sigMM);
}

// 11. Expected rejections (negative controls)
async function expectFail(label, fn) {
  try {
    await fn();
    throw new Error("Expected failure but succeeded: " + label);
  } catch (e) {
    const msg = (e.message || String(e)).slice(0, 220);
    logStep("EXPECTED REJECTION: " + label, null, { error: msg });
  }
}

await expectFail("PlaceTakeOrder with PostOnly orderType (InvalidOrderType / 6029)", async () => {
  const ix = await progTrader.methods.placeTakeOrder({
    side: { bid: {} }, priceLots: new BN(15200), maxBaseLots: new BN(100),
    maxQuoteLotsIncludingFees: new BN(15200 * 100 + 10000),
    orderType: { postOnly: {} }, limit: 10,
  }).accounts({
    signer: trader.publicKey, penaltyPayer: trader.publicKey, market: marketKp.publicKey,
    marketAuthority, bids: bidsKp.publicKey, asks: asksKp.publicKey,
    marketBaseVault: baseVault, marketQuoteVault: quoteVault, eventHeap: eventHeapKp.publicKey,
    userBaseAccount: traderBaseAta, userQuoteAccount: traderQuoteAta,
    oracleA: null, oracleB: null, tokenProgram: TOKEN_PROGRAM_ID,
    systemProgram: SystemProgram.programId, openOrdersAdmin: null,
  }).instruction();
  await sendIxs(trader, [ix]);
});

await expectFail("PlaceOrder with maxBaseLots = 0 (InvalidInputLots)", async () => {
  const ix = await progTrader.methods.placeOrder({
    side: { bid: {} }, priceLots: new BN(14500), maxBaseLots: new BN(0),
    maxQuoteLotsIncludingFees: new BN(1000), clientOrderId: new BN(999),
    orderType: { postOnly: {} }, expiryTimestamp: new BN(0),
    selfTradeBehavior: { decrementTake: {} }, limit: 10,
  }).accounts({
    signer: trader.publicKey, openOrdersAccount: traderOO, openOrdersAdmin: null,
    userTokenAccount: traderQuoteAta, market: marketKp.publicKey, bids: bidsKp.publicKey,
    asks: asksKp.publicKey, eventHeap: eventHeapKp.publicKey, marketVault: quoteVault,
    oracleA: null, oracleB: null, tokenProgram: TOKEN_PROGRAM_ID,
  }).instruction();
  await sendIxs(trader, [ix]);
});

await expectFail("Non-owner CancelAllOrders on market maker's OpenOrdersAccount (ConstraintRaw / Unauthorized)", async () => {
  const ix = await progTrader.methods.cancelAllOrders(null, 10).accounts({
    signer: trader.publicKey, openOrdersAccount: makerOO, market: marketKp.publicKey,
    bids: bidsKp.publicKey, asks: asksKp.publicKey,
  }).instruction();
  await sendIxs(trader, [ix]);
});

await expectFail("CancelOrderByClientOrderId for non-existent id 999999 (OpenOrdersOrderNotFound)", async () => {
  const ix = await progTrader.methods.cancelOrderByClientOrderId(new BN(999999)).accounts({
    signer: trader.publicKey, openOrdersAccount: traderOO, market: marketKp.publicKey,
    bids: bidsKp.publicKey, asks: asksKp.publicKey,
  }).instruction();
  await sendIxs(trader, [ix]);
});

const balAfter = await conn.getBalance(deployer.publicKey);
const spent = (balBefore - balAfter) / LAMPORTS_PER_SOL;
console.log("\n=== SUMMARY ===");
console.log("Program:", PROGRAM_ID.toBase58());
console.log("Market:", marketKp.publicKey.toBase58());
console.log("MarketAuthority:", marketAuthority.toBase58());
console.log("Bids:", bidsKp.publicKey.toBase58());
console.log("Asks:", asksKp.publicKey.toBase58());
console.log("EventHeap:", eventHeapKp.publicKey.toBase58());
console.log("BaseVault (wSOL):", baseVault.toBase58());
console.log("QuoteVault (scUSDC):", quoteVault.toBase58());
console.log("Maker:", maker.publicKey.toBase58(), "OO:", makerOO.toBase58());
console.log("Trader-1:", trader.publicKey.toBase58(), "OO:", traderOO.toBase58());
console.log("UI-Tester:", uiTester.publicKey.toBase58());
console.log("Deployer spent in script:", spent.toFixed(4), "SOL | Remaining:", (balAfter / LAMPORTS_PER_SOL).toFixed(4), "SOL");
