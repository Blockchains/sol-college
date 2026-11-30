// Devnet end-to-end flow for orca-whirlpools (copy of https://github.com/Blockchains/whirlpools/blob/a32c8134e90061a4604e5c211e18994103da89d4/scripts/solcollege-devnet/bootstrap.mjs).
// Usage: from the fork's scripts/solcollege-devnet/ (npm install), node orca-whirlpools.mjs [bootstrap|all|negative]. Never prints keys.
// Sol.College: bootstrap the Sol.College Devnet Whirlpools deployment, then run the proof flow.
// Idempotent: state.json holds public addresses only. Keys are read from local files and never printed.
import fs from "node:fs";
import os from "node:os";
import {
  createSolanaRpc, address, createKeyPairSignerFromBytes, generateKeyPairSigner, pipe,
  createTransactionMessage, setTransactionMessageFeePayerSigner, setTransactionMessageLifetimeUsingBlockhash,
  appendTransactionMessageInstructions, signTransactionMessageWithSigners, getBase64EncodedWireTransaction,
  getSignatureFromTransaction, lamports,
} from "@solana/kit";
import { getCreateAccountInstruction, getTransferSolInstruction } from "@solana-program/system";
import {
  getInitializeMint2Instruction, getMintSize, getCreateAssociatedTokenIdempotentInstructionAsync,
  getMintToInstruction, findAssociatedTokenPda, TOKEN_PROGRAM_ADDRESS,
} from "@solana-program/token";
import {
  WhirlpoolDeployment, getInitializeConfigInstruction, getInitializeFeeTierInstruction, getFeeTierAddress,
  fetchMaybeWhirlpoolsConfig, fetchMaybeFeeTier, fetchWhirlpool, getSwapV2InstructionDataDecoder, getSwapV2InstructionDataEncoder,
} from "@orca-so/whirlpools-client";
import {
  createConcentratedLiquidityPoolInstructions, openPositionInstructions, swapInstructions, orderMints,
  harvestPositionInstructions, fetchPositionsForOwner,
} from "@orca-so/whirlpools";
import { setRpc } from "@orca-so/tx-sender";
import { getSetComputeUnitLimitInstruction, getSetComputeUnitPriceInstruction } from "@solana-program/compute-budget";

const PROGRAM = address("WhihafSAUSHCZvRvSXZ1DPAsaKfRZdrt2BgjqZ3pdSB");
const SOL = address("So11111111111111111111111111111111111111112");
const TICK_SPACING = 64, FEE_RATE = 3000, PROTOCOL_FEE_RATE = 300; // 0.30% pool fee, 3% of it to protocol
const STATE = new URL("./state.json", import.meta.url);
const LOG = new URL(`./logs/whirlpools-${new Date().toISOString().slice(0, 10)}.jsonl`, import.meta.url);
fs.mkdirSync(new URL("./logs/", import.meta.url), { recursive: true });
const state = fs.existsSync(STATE) ? JSON.parse(fs.readFileSync(STATE)) : {};
const save = () => fs.writeFileSync(STATE, JSON.stringify(state, null, 1));
const log = (o) => { const r = { t: new Date().toISOString(), ...o }; fs.appendFileSync(LOG, JSON.stringify(r, J) + "\n"); console.log(JSON.stringify(r, J)); };
const J = (k, v) => (typeof v === "bigint" ? String(v) : v);

const cfg = fs.readFileSync(os.homedir() + "/.config/solana/cli/config.yml", "utf8");
const RPC_URL = process.env.RPC_URL || cfg.match(/json_rpc_url:\s*"?([^"\n]+)"?/)[1];
const rpc = createSolanaRpc(RPC_URL);
await setRpc(RPC_URL, { pollIntervalMs: 1000, resendOnPoll: true });
const loadKey = async (p) => createKeyPairSignerFromBytes(new Uint8Array(JSON.parse(fs.readFileSync(p))));
const admin = await loadKey(os.homedir() + "/.config/solana/id.json");
const KEYDIR = process.env.KEYDIR || os.homedir() + "/.config/solcollege-whirlpools"; fs.mkdirSync(KEYDIR, { recursive: true, mode: 0o700 });
async function keyFile(name) { // practice identities / account keypairs, kept outside any repo
  const p = `${KEYDIR}/${name}.json`;
  if (!fs.existsSync(p)) {
    const { Keypair } = await import("./kp.mjs"); fs.writeFileSync(p, JSON.stringify(await Keypair()), { mode: 0o600 });
  }
  return loadKey(p);
}

async function send(label, ixs, payer = admin) {
  const cb = [getSetComputeUnitLimitInstruction({ units: 800_000 }), getSetComputeUnitPriceInstruction({ microLamports: 20_000 })];
  const sig = await sendRaw([...cb, ...ixs], payer, false);
  const { value } = await rpc.getSignatureStatuses([sig]).send();
  if (value[0]?.err) { log({ label, ok: false, sig, err: value[0].err }); throw new Error("failed " + label); }
  log({ label, ok: true, sig }); return sig;
}
async function sendRaw(ixs, payer, skipPreflight) {
  for (let attempt = 0; attempt < 4; attempt++) {
    const { value: bh } = await rpc.getLatestBlockhash({ commitment: "confirmed" }).send();
    const msg = pipe(createTransactionMessage({ version: 0 }), (m) => setTransactionMessageFeePayerSigner(payer, m),
      (m) => setTransactionMessageLifetimeUsingBlockhash(bh, m), (m) => appendTransactionMessageInstructions(ixs, m));
    const tx = await signTransactionMessageWithSigners(msg);
    const sig = getSignatureFromTransaction(tx);
    const wire = getBase64EncodedWireTransaction(tx);
    for (let i = 0; i < 45; i++) {
      if (i % 3 === 0) await rpc.sendTransaction(wire, { encoding: "base64", skipPreflight, maxRetries: 0n }).send().catch((e) => { if (i === 0) throw e; });
      await new Promise((r) => setTimeout(r, 1000));
      const { value } = await rpc.getSignatureStatuses([sig]).send();
      if (value[0]?.confirmationStatus === "confirmed" || value[0]?.confirmationStatus === "finalized") return sig;
    }
  }
  throw new Error("not confirmed");
}
// Send without preflight so a rejected tx lands on-chain with its error (negative cases)
async function sendExpectFail(label, ixs, payer) {
  const sig = await sendRaw(ixs, payer, true);
  for (let i = 0; i < 60; i++) {
    const { value } = await rpc.getSignatureStatuses([sig]).send();
    if (value[0]?.confirmationStatus) {
      const t = await rpc.getTransaction(sig, { maxSupportedTransactionVersion: 0, commitment: "confirmed" }).send();
      const logs = (t?.meta?.logMessages || []).filter((l) => /Error|failed|AnchorError/.test(l)).slice(0, 3);
      log({ label, ok: value[0].err === null, expected_failure: true, sig, err: value[0].err, logs }); return sig;
    }
  }
  throw new Error("not confirmed " + label);
}

const step = process.argv[2] || "all";
const dep = () => WhirlpoolDeployment.custom(PROGRAM, address(state.config));

// 1. WhirlpoolsConfig (admin-gated: is_admin_key) + fee tier 64 @ 0.30%
if (!state.config || !(await fetchMaybeWhirlpoolsConfig(rpc, address(state.config))).exists) {
  const config = await keyFile("whirlpools-config");
  state.config = config.address; save();
  await send("initialize_config", [getInitializeConfigInstruction({ config, funder: admin, feeAuthority: admin.address,
    collectProtocolFeesAuthority: admin.address, rewardEmissionsSuperAuthority: admin.address, defaultProtocolFeeRate: PROTOCOL_FEE_RATE },
    { programAddress: PROGRAM })]);
}
const [feeTier] = await getFeeTierAddress(TICK_SPACING, dep());
if (!(await fetchMaybeFeeTier(rpc, feeTier)).exists) {
  await send("initialize_fee_tier", [getInitializeFeeTierInstruction({ config: address(state.config), feeTier, funder: admin,
    feeAuthority: admin, tickSpacing: TICK_SPACING, defaultFeeRate: FEE_RATE }, { programAddress: PROGRAM })]);
}
state.feeTier = feeTier; save();

// 2. Practice quote token scUSDC (6 decimals), admin is mint authority
if (!state.scUSDC) {
  const mint = await keyFile("scusdc-mint");
  const space = getMintSize();
  const rent = await rpc.getMinimumBalanceForRentExemption(BigInt(space)).send();
  const ata = await getCreateAssociatedTokenIdempotentInstructionAsync({ payer: admin, owner: admin.address, mint: mint.address });
  const [adminAta] = await findAssociatedTokenPda({ owner: admin.address, mint: mint.address, tokenProgram: TOKEN_PROGRAM_ADDRESS });
  await send("create_scusdc_mint", [
    getCreateAccountInstruction({ payer: admin, newAccount: mint, lamports: rent, space, programAddress: TOKEN_PROGRAM_ADDRESS }),
    getInitializeMint2Instruction({ mint: mint.address, decimals: 6, mintAuthority: admin.address }),
    ata, getMintToInstruction({ mint: mint.address, token: adminAta, mintAuthority: admin, amount: 100_000_000_000_000n }), // 100M scUSDC
  ]);
  state.scUSDC = mint.address; save();
}

// 3. SOL/scUSDC concentrated-liquidity pool, initial price 150 scUSDC per SOL
if (!state.pool) {
  const [a, b] = orderMints(SOL, address(state.scUSDC));
  const initialPrice = a === SOL ? 150 : 1 / 150;
  const { poolAddress, instructions, initializationCost } = await createConcentratedLiquidityPoolInstructions(rpc, a, b, TICK_SPACING,
    { initialPrice, funder: admin, whirlpoolDeployment: dep() });
  await send("initialize_pool_v2 + tick arrays", instructions);
  Object.assign(state, { pool: poolAddress, mintA: a, mintB: b, initialPrice, poolInitLamports: String(initializationCost) }); save();
}
const solIsA = state.mintA === SOL;

// 4. Seed liquidity: concentrated position 100..225 scUSDC/SOL with up to 50 SOL + matching scUSDC
if (!state.seedPosition) {
  const solMax = 50_000_000_000n, usdcMax = 9_000_000_000_000n;
  const [lo, hi] = solIsA ? [100, 225] : [1 / 225, 1 / 100];
  const { instructions, positionMint } = await openPositionInstructions(rpc, address(state.pool),
    { tokenMaxA: solIsA ? solMax : usdcMax, tokenMaxB: solIsA ? usdcMax : solMax }, lo, hi,
    { slippageToleranceBps: 100, funder: admin, whirlpoolDeployment: dep() });
  await send("open_position + increase_liquidity (seed 100–225)", instructions);
  state.seedPosition = positionMint; save();
}

if (step === "bootstrap") process.exit(0);

const swapIx = async (who, mint, amount, slip = 100) => swapInstructions(rpc, { inputAmount: amount, mint }, address(state.pool),
  { slippageToleranceBps: slip, signer: who, whirlpoolDeployment: dep() });
let s;
if (step !== "negative") {
// 5. Practice identity "student-1": funded with 2 SOL, swaps both ways, opens its own narrow position
const studentP = await keyFile("student-1");
const student = studentP;
state.student = student.address; save();
const bal = (await rpc.getBalance(student.address).send()).value;
if (bal < 1_000_000_000n) await send("fund student-1 (2 SOL)", [getTransferSolInstruction({ source: admin, destination: student.address, amount: lamports(2_000_000_000n) })]);

s = await swapIx(student, SOL, 500_000_000n);
log({ label: "quote 0.5 SOL -> scUSDC", estOut: String(s.quote.tokenEstOut), minOut: String(s.quote.tokenMinOut) });
await send("student-1 swap 0.5 SOL -> scUSDC", s.instructions, student);
s = await swapIx(student, address(state.scUSDC), 30_000_000n);
log({ label: "quote 30 scUSDC -> SOL", estOut: String(s.quote.tokenEstOut), minOut: String(s.quote.tokenMinOut) });
await send("student-1 swap 30 scUSDC -> SOL", s.instructions, student);

const [lo, hi] = solIsA ? [130, 175] : [1 / 175, 1 / 130];
const op = await openPositionInstructions(rpc, address(state.pool),
  { tokenMaxA: solIsA ? 200_000_000n : 20_000_000n, tokenMaxB: solIsA ? 20_000_000n : 200_000_000n }, lo, hi,
  { slippageToleranceBps: 100, funder: student, whirlpoolDeployment: dep() });
await send("student-1 open_position 130–175 + increase_liquidity", op.instructions, student);
state.studentPosition = op.positionMint; save();
// one more swap through the student's range so the position earns fees, then harvest them
s = await swapIx(admin, SOL, 2_000_000_000n);
await send("admin swap 2 SOL -> scUSDC (crosses student range)", s.instructions);
const hv = await harvestPositionInstructions(rpc, op.positionMint, { authority: student, whirlpoolDeployment: dep() });
log({ label: "harvest quote", feesA: String(hv.feesQuote.feeOwedA), feesB: String(hv.feesQuote.feeOwedB) });
await send("student-1 harvest fees (update_fees_and_rewards + collect_fees_v2)", hv.instructions, student);

}
const student = await keyFile("student-1");
// 6. Negative cases (land on-chain with their error)
const intruder = await keyFile("intruder-1");
if (process.argv[3] !== "swaponly") {
if ((await rpc.getBalance(intruder.address).send()).value < 50_000_000n)
  await send("fund intruder-1 (0.1 SOL)", [getTransferSolInstruction({ source: admin, destination: intruder.address, amount: lamports(100_000_000n) })]);
const fakeCfg = await generateKeyPairSigner();
await sendExpectFail("REJECT initialize_config by non-admin (is_admin_key constraint)", [getInitializeConfigInstruction({ config: fakeCfg, funder: intruder,
  feeAuthority: intruder.address, collectProtocolFeesAuthority: intruder.address, rewardEmissionsSuperAuthority: intruder.address, defaultProtocolFeeRate: 300 },
  { programAddress: PROGRAM })], intruder);
}
// swap whose minimum output is 2x the honest quote -> AmountOutBelowMinimum
s = await swapIx(student, SOL, 100_000_000n);
const ixs = s.instructions.map((ix) => {
  if (ix.programAddress !== PROGRAM) return ix;
  const d = getSwapV2InstructionDataDecoder().decode(ix.data);
  return { ...ix, data: getSwapV2InstructionDataEncoder().encode({ ...d, otherAmountThreshold: s.quote.tokenEstOut * 2n }) };
});
await sendExpectFail("REJECT swap with min-out 2x quote (AmountOutBelowMinimum)", ixs, student);

const pool = await fetchWhirlpool(rpc, address(state.pool));
state.poolSnapshot = { liquidity: String(pool.data.liquidity), tickCurrentIndex: pool.data.tickCurrentIndex, sqrtPrice: String(pool.data.sqrtPrice),
  vaultA: pool.data.tokenVaultA, vaultB: pool.data.tokenVaultB, at: new Date().toISOString() };
save(); log({ label: "pool snapshot", ...state.poolSnapshot });
