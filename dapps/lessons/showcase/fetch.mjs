// Read-only devnet snapshot for the top-5 lesson charts. No signing, no SOL spent.
import { Connection, PublicKey } from "@solana/web3.js";
import anchor from "@coral-xyz/anchor";
import fs from "fs";
const RPC = process.env.RPC || "https://api.devnet.solana.com";
const c = new Connection(RPC, "confirmed");
const K = (s) => new PublicKey(s);
const tok = async (a) => (await c.getTokenAccountBalance(K(a))).value;
const out = { fetched_at: new Date().toISOString(), rpc: "devnet", slot: await c.getSlot() };
const ep = await c.getEpochInfo(); out.epoch = ep.epoch; out.epoch_progress = ep.slotIndex / ep.slotsInEpoch;
// Raydium CPMM pool vaults
out.raydium = { pool: "7kWGbVw9rgJf7CFJw1Sg6hALtV8M8wQQ9HvTLwMpFcLv", wsol: await tok("AXLLuHKHeXNcGrBweHXVhtJp46LHazXay9oDxq7zf7u3"), scusdc: await tok("BuMkd4KsyTgsmmE7eXTPYwgkiX6WgChYb68rmWvrUYEb"), lp_supply: (await c.getTokenSupply(K("6cs7jMvMbjbCEpSzXXGA39k9APCuQowMo6vsSb6vsG78"))).value };
// Meteora DAMM v2 pool vaults
out.meteora = { pool: "44uZMymm1CNrefQ8k63rcvJsTtBabrEJxER3a3BEqLWn", wsol: await tok("CFBwfMu3Rq41K2jvYxoydwBcYyTRw4iaWBPfnCFozSFf"), scusdc: await tok("5Wr32GHW9DgVAe4ezY5cM9XsULP35Yv9KnoikfjSdtAp") };
// Orca whirlpool raw fields
{ const a = await c.getAccountInfo(K("7FsZHheBiTa8ByJDrAw2X7QhpUvCisVbuoKFAezHzQsJ")); const d = Buffer.from(a.data);
  const u128 = (o) => (d.readBigUInt64LE(o) + (d.readBigUInt64LE(o + 8) << 64n)).toString();
  const va = new PublicKey(d.subarray(133, 165)).toBase58(), vb = new PublicKey(d.subarray(213, 245)).toBase58();
  out.orca = { pool: "7FsZHheBiTa8ByJDrAw2X7QhpUvCisVbuoKFAezHzQsJ", tick_spacing: d.readUInt16LE(41), fee_rate: d.readUInt16LE(45), liquidity: u128(49), sqrt_price_x64: u128(65), tick_current: d.readInt32LE(81),
    mint_a: new PublicKey(d.subarray(101, 133)).toBase58(), vault_a: va, mint_b: new PublicKey(d.subarray(181, 213)).toBase58(), vault_b: vb, vault_a_bal: await tok(va), vault_b_bal: await tok(vb) }; }
// Marinade state via IDL
{ const idl = JSON.parse(fs.readFileSync("../idl.json")); const coder = new anchor.BorshAccountsCoder(idl);
  const a = await c.getAccountInfo(K("F5XM3QKYBsrs8fpEPcLr9TfExa4RoZ83f6YFwmfaN1U6")); const s = coder.decode("State", a.data);
  const B = (x) => x.toString();
  out.marinade = { state: "F5XM3QKYBsrs8fpEPcLr9TfExa4RoZ83f6YFwmfaN1U6", msol_supply: B(s.msol_supply), msol_price: B(s.msol_price), available_reserve: B(s.available_reserve_balance), circulating_ticket_balance: B(s.circulating_ticket_balance),
    total_active: B(s.validator_system.total_active_balance), delayed_cooling: B(s.stake_system.delayed_unstake_cooling_down), emergency_cooling: B(s.emergency_cooling_down),
    lp_min_bp: s.liq_pool.lp_min_fee.basis_points, lp_max_bp: s.liq_pool.lp_max_fee.basis_points, lp_target: B(s.liq_pool.lp_liquidity_target), treasury_cut_bp: s.liq_pool.treasury_cut.basis_points, lp_supply: B(s.liq_pool.lp_supply), rent_exempt_for_token_acc: B(s.rent_exempt_for_token_acc),
    sol_leg: await c.getBalance(K("G1rMG1WNBubgdbB7CwdV4ZddYiTpsYQ49hRBnUYSLaLz")), msol_leg: await tok("FLbqCVfiE4fi9As2PNdhXwd9BMviBDckZtAtWg43Kdhh"), reserve: await c.getBalance(K("heP77X4R3z6Q4hBvQ3rfhpWpx7AbcqLXmrCUQ1zSb19")),
    stake_account: await c.getBalance(K("4fZeCaDsACCu9jyesiPPcrNCvBiNNnCf5U761Sopi6LL")) }; }
// Squads multisig raw
{ const a = await c.getAccountInfo(K("9swHx1hZDzL7uS1SuPbFCRxKrsSpn8wwt9Hn4vt7jWBY")); const d = Buffer.from(a.data);
  let o = 8 + 32 + 32; const threshold = d.readUInt16LE(o); o += 2; const time_lock = d.readUInt32LE(o); o += 4; const tx_index = d.readBigUInt64LE(o).toString(); o += 8; const stale = d.readBigUInt64LE(o).toString(); o += 8;
  const has = d[o]; o += 1 + (has ? 32 : 0); o += 1; const n = d.readUInt32LE(o); o += 4; const members = [];
  for (let i = 0; i < n; i++) { members.push({ address: new PublicKey(d.subarray(o, o + 32)).toBase58(), mask: d[o + 32] }); o += 33; }
  out.squads = { multisig: "9swHx1hZDzL7uS1SuPbFCRxKrsSpn8wwt9Hn4vt7jWBY", threshold, time_lock, transaction_index: tx_index, stale_transaction_index: stale, members, vault: "ErsW3HochjVKx3PVF8TxEFGxxBmULQNphm7PznGjSw3x", vault_balance: await c.getBalance(K("ErsW3HochjVKx3PVF8TxEFGxxBmULQNphm7PznGjSw3x")) }; }
fs.writeFileSync("/workspace/sol-college/top5/data/snapshot.json", JSON.stringify(out, null, 1));
console.log(JSON.stringify(out, null, 1));
