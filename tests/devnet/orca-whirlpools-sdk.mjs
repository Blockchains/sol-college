// Full position lifecycle driven by the official @orca-so/whirlpools-sdk (0.22.0)
// against the Sol.College Devnet Whirlpools deployment.
// Usage: KEYPAIR=path/to/devnet-keypair.json node sdk-lifecycle.mjs  (RPC from your solana CLI config)
import { AnchorProvider, Wallet, BN } from "@coral-xyz/anchor";
import { Percentage, DecimalUtil } from "@orca-so/common-sdk";
import {
  WhirlpoolContext, buildWhirlpoolClient, swapQuoteByInputToken, PDAUtil, PriceMath, TickUtil,
  increaseLiquidityQuoteByInputTokenWithParamsUsingPriceDeviation, decreaseLiquidityQuoteByLiquidityWithParams,
  collectFeesQuote, collectRewardsQuote, TokenExtensionUtil, IGNORE_CACHE,
} from "@orca-so/whirlpools-sdk";
import { Connection, Keypair, PublicKey, SYSVAR_CLOCK_PUBKEY } from "@solana/web3.js";
import fs from "node:fs"; import os from "node:os";

const PROGRAM_ID = new PublicKey("WhihafSAUSHCZvRvSXZ1DPAsaKfRZdrt2BgjqZ3pdSB");
const POOL = new PublicKey("7FsZHheBiTa8ByJDrAw2X7QhpUvCisVbuoKFAezHzQsJ");
const SOL = new PublicKey("So11111111111111111111111111111111111111112");
const LOG = process.env.LOG ?? new URL("./logs/whirlpools-sdk-2026-11-30.jsonl", import.meta.url).pathname;
const cfg = fs.readFileSync(os.homedir() + "/.config/solana/cli/config.yml", "utf8");
const rpcUrl = cfg.match(/json_rpc_url:\s*"?([^"\n]+)"?/)[1];
const kp = Keypair.fromSecretKey(Uint8Array.from(JSON.parse(fs.readFileSync(process.env.KEYPAIR, "utf8"))));
const connection = new Connection(rpcUrl, "confirmed");
const provider = new AnchorProvider(connection, new Wallet(kp), { commitment: "confirmed" });
const ctx = WhirlpoolContext.withProvider(provider, undefined, undefined, undefined, PROGRAM_ID);
const client = buildWhirlpoolClient(ctx);
const log = (step, sig, extra = {}) => {
  const e = { ts: new Date().toISOString(), sdk: "@orca-so/whirlpools-sdk@0.22.0", step, sig, wallet: kp.publicKey.toBase58(), ...extra };
  fs.appendFileSync(LOG, JSON.stringify(e) + "\n"); console.log(step, sig, JSON.stringify(extra));
};
const s = (bn) => bn?.toString();
const chainTime = async () => new BN((await connection.getAccountInfo(SYSVAR_CLOCK_PUBKEY)).data.readBigInt64LE(32).toString());

const pool = await client.getPool(POOL, IGNORE_CACHE);
const d = pool.getData();
const price = PriceMath.sqrtPriceX64ToPrice(d.sqrtPrice, 9, 6);
console.log("pool price", price.toString(), "tick", d.tickCurrentIndex);

// 1. swap 0.05 SOL -> scUSDC
let q = await swapQuoteByInputToken(pool, SOL, new BN(50_000_000), Percentage.fromFraction(1, 100), PROGRAM_ID, ctx.fetcher, IGNORE_CACHE);
log("sdk_swap_sol_to_scusdc", await (await pool.swap(q)).buildAndExecute(), { in: s(q.estimatedAmountIn), out: s(q.estimatedAmountOut) });

// 2. open ±5% position with 0.02 SOL (quote against the post-swap price)
const d2 = await pool.refreshData();
const lower = TickUtil.getInitializableTickIndex(PriceMath.priceToTickIndex(price.mul(0.95), 9, 6), d.tickSpacing);
const upper = TickUtil.getInitializableTickIndex(PriceMath.priceToTickIndex(price.mul(1.05), 9, 6), d.tickSpacing);
const tokenExtensionCtx = await TokenExtensionUtil.buildTokenExtensionContext(ctx.fetcher, d);
const inc = increaseLiquidityQuoteByInputTokenWithParamsUsingPriceDeviation({
  inputTokenAmount: new BN(20_000_000), inputTokenMint: SOL, tokenMintA: d.tokenMintA, tokenMintB: d.tokenMintB,
  tickCurrentIndex: d2.tickCurrentIndex, sqrtPrice: d2.sqrtPrice, tickLowerIndex: lower, tickUpperIndex: upper,
  tokenExtensionCtx, slippageTolerance: Percentage.fromFraction(1, 100),
}, Percentage.fromFraction(1, 100)); // -> tokenMaxA/B plus minSqrtPrice/maxSqrtPrice bounds
const { positionMint, tx: openTx } = await pool.openPosition(lower, upper, inc);
log("sdk_open_position", await openTx.buildAndExecute(), { positionMint: positionMint.toBase58(), lower, upper, liquidity: s(inc.liquidityAmount), estA: s(inc.tokenEstA), estB: s(inc.tokenEstB) });
const posAddr = PDAUtil.getPosition(PROGRAM_ID, positionMint).publicKey;

// 3. swap back scUSDC -> SOL through the range so the position earns fees
await pool.refreshData();
q = await swapQuoteByInputToken(pool, d.tokenMintB, new BN(2_000_000), Percentage.fromFraction(1, 100), PROGRAM_ID, ctx.fetcher, IGNORE_CACHE);
log("sdk_swap_scusdc_to_sol", await (await pool.swap(q)).buildAndExecute(), { in: s(q.estimatedAmountIn), out: s(q.estimatedAmountOut) });

await new Promise((r) => setTimeout(r, 15000));

// 4. quote + collect fees and rewards
let position = await client.getPosition(posAddr, IGNORE_CACHE);
const wd = await pool.refreshData();
const [tl, tu] = [position.getLowerTickData(), position.getUpperTickData()];
const fees = collectFeesQuote({ whirlpool: wd, position: position.getData(), tickLower: tl, tickUpper: tu, tokenExtensionCtx });
const rewards = collectRewardsQuote({ whirlpool: wd, position: position.getData(), tickLower: tl, tickUpper: tu, tokenExtensionCtx, timeStampInSeconds: await chainTime() });
log("sdk_collect_fees", await (await position.collectFees(true)).buildAndExecute(), { feeOwedA: s(fees.feeOwedA), feeOwedB: s(fees.feeOwedB) });
const rtx = await position.collectRewards(undefined, true);
for (const t of rtx) log("sdk_collect_rewards", await t.buildAndExecute(), { rewardOwed0_quote: s(rewards.rewardOwed[0]) });

// 5. decrease 50%
position = await client.getPosition(posAddr, IGNORE_CACHE);
const half = position.getData().liquidity.divn(2);
const dec = decreaseLiquidityQuoteByLiquidityWithParams({
  liquidity: half, slippageTolerance: Percentage.fromFraction(1, 100), sqrtPrice: wd.sqrtPrice,
  tickCurrentIndex: wd.tickCurrentIndex, tickLowerIndex: lower, tickUpperIndex: upper, tokenExtensionCtx,
});
log("sdk_decrease_liquidity_50", await (await position.decreaseLiquidity(dec)).buildAndExecute(), { liquidity: s(half), minA: s(dec.tokenMinA), minB: s(dec.tokenMinB) });

// 6. close (withdraws rest, collects fees+rewards, burns NFT, closes position)
const closeTxs = await pool.closePosition(posAddr, Percentage.fromFraction(1, 100));
for (const t of closeTxs) log("sdk_close_position", await t.buildAndExecute(), {});
const gone = (await connection.getAccountInfo(posAddr)) === null;
log("sdk_position_account_closed", null, { position: posAddr.toBase58(), closed: gone });
process.exit(0);
