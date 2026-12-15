// Approve pending seat requests on Sol.College's Phoenix (phoenix-v1) devnet market.
// Runs from .github/workflows/phoenix-seat-approver.yml with the devnet-only market-authority key in the
// PHOENIX_DEVNET_MARKET_AUTHORITY secret (a JSON byte array). Locally: node phoenix-approve-seats.mjs <keypair.json>.
// It only sends ChangeSeatStatus(NotApproved -> Approved) = instruction 104 for seats of this one market.
import fs from "fs";
import { Connection, Keypair, PublicKey, Transaction, TransactionInstruction, sendAndConfirmTransaction } from "@solana/web3.js";
const D = JSON.parse(fs.readFileSync(new URL("../../dapps/deployed/phoenix-v1.json", import.meta.url), "utf8")).accounts;
const PROGRAM = new PublicKey(D.program), MARKET = new PublicKey(D.market), LOG = new PublicKey(D.log_authority);
const secret = process.env.PHOENIX_DEVNET_MARKET_AUTHORITY || (process.argv[2] && fs.readFileSync(process.argv[2], "utf8"));
if (!secret) { console.error("set PHOENIX_DEVNET_MARKET_AUTHORITY or pass a keypair file"); process.exit(1); }
const authority = Keypair.fromSecretKey(Uint8Array.from(JSON.parse(secret)));
if (authority.publicKey.toBase58() !== D.market_authority) { console.error("key is not the market authority"); process.exit(1); }
const conn = new Connection(process.env.SOLANA_RPC || "https://api.devnet.solana.com", "confirmed");
// Seat: discriminant u64 | market 32 | trader 32 | approval_status u64 | padding 6 x u64  (128 bytes)
const seats = await conn.getProgramAccounts(PROGRAM, { filters: [{ dataSize: 128 }, { memcmp: { offset: 8, bytes: MARKET.toBase58() } }] });
const pending = seats.filter((s) => s.account.data.readBigUInt64LE(72) === 0n);
console.log(JSON.stringify({ step: "scan", seats: seats.length, pending: pending.length }));
for (let i = 0; i < pending.length; i += 6) {
  const tx = new Transaction();
  for (const s of pending.slice(i, i + 6)) tx.add(new TransactionInstruction({ programId: PROGRAM, data: Buffer.from([104, 1]), keys: [
    { pubkey: PROGRAM, isSigner: false, isWritable: false }, { pubkey: LOG, isSigner: false, isWritable: false }, { pubkey: MARKET, isSigner: false, isWritable: true },
    { pubkey: authority.publicKey, isSigner: true, isWritable: false }, { pubkey: s.pubkey, isSigner: false, isWritable: true }] }));
  const sig = await sendAndConfirmTransaction(conn, tx, [authority], { commitment: "confirmed" });
  console.log(JSON.stringify({ step: "approved", traders: pending.slice(i, i + 6).map((s) => new PublicKey(s.account.data.subarray(40, 72)).toBase58()), sig }));
}
