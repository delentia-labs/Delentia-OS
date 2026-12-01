# Data protection and AI rules: what Delentia is designed to support

> **Read this first.**
> - This page is **not legal advice** and **not a compliance claim**. Nothing in Delentia is certified for Thailand's PDPA, the EU's GDPR, the EU AI Act or any other law.
> - Compliance is a property of an **organisation and its deployment**: its lawful basis for processing, its notices, its contracts, its people and its processes. Software can only help.
> - This page says which duties the runtime has a mechanism for, how to use it, and what is missing.
>
> Last checked against the code: 2026-12-01. Section numbers of Thailand's PDPA were checked against the Royal Gazette text of B.E. 2562 (2019). Laws change: check the current text and ask a lawyer.

## The idea in one paragraph

Data-protection laws and the newer rules for AI systems ask questions that are close to the core of Delentia:
* who allowed this;
* where did the data go;
* can it be erased;
* can it be shown afterwards what happened;
* was a human in charge.

Delentia's answer is architectural. The model proposes; your rules and your signature decide; every action leaves a record. Your policy is **data, not code**: the owner's policy for A, the sovereignty policy and the Law Pack can be changed when a rule changes, without waiting for a new release.

## What exists, duty by duty

Status: ✔ built and tested · ◐ partly · ✖ not built. Commands marked *(PR #361)* are in an open pull request, not yet in a release.

### Personal data (Thailand's PDPA, and similar duties in GDPR)

| Duty | Mechanism in Delentia | Status | How |
|---|---|---|---|
| **Transfers abroad** (PDPA s.28-29; GDPR Chapter V) | A sovereignty policy checks every model call **before it is sent**. A call outside the allowed regions is refused. Personal data in a permitted cross-border call is blocked or replaced by placeholders. An endpoint whose location is unknown counts as cross-border. The scanner knows Thai national ID, Japanese My Number, Chinese resident ID, Korean RRN, e-mail, phone and card numbers. The same check applies to web search, remote MCP arguments, `browser_act` and *(PR #361)* the address of a crawled or browsed page | ◐ the TypeScript MCP bridge is not checked | `delentia sovereignty set --region TH`, the Desk Sovereignty page; [runtime features](../reference/runtime-features.md) |
| **Use a model in your own country** | Any OpenAI-compatible endpoint (a national provider, vLLM or llama.cpp in your country) or a local model. You declare where it processes data | ✔ | `delentia model set ... --provider openai-compat --kind in_region --region TH` |
| **Right of access** (PDPA s.30; GDPR Art.15) and **portability** (PDPA s.31; GDPR Art.20) | One JSON file with everything this database holds under a person's namespace. It never includes another person's text, never overwrites, and the audit row records its hash only | ◐ *(PR #361)*. Covers this database only | `delentia memory export <namespace> --out file.json` |
| **Right to erasure** (PDPA s.33; GDPR Art.17) | Erasure by destroying the person's key. It needs an approver's signature. Text columns are scrubbed in every table that carries their namespace, and the file is compacted. The audit chain keeps verifying | ◐ backups made earlier still hold the text (`delentia backup erasure-check` lists them); the skills database and audit rows written before sealing are reported, not erased | `delentia memory erase-request / erase-sign / erase`; [your data](../demo/YOUR_DATA_EN.md) |
| **Retention** | A report of what is older than a period, per person, and a soft revoke of one person's old memories. The rows stay and are no longer used; it is not erasure | ◐ *(PR #361)*. No automatic deletion on a schedule | `delentia memory retention --older-than-days N` |
| **Security of processing** (PDPA s.37(1); GDPR Art.32) | Signed approvals: Ed25519 keys, or a passkey such as Windows Hello. Audit text sealed per person. Keys kept outside the database. Model keys encrypted for your Windows account. Backups leave keys out. The agent's shell refuses secret files | ◐ the local shell is not a sandbox; no OS-level isolation | [threat model](../security/THREAT_MODEL.md) |
| **Breach notification** (PDPA s.37(4), within 72 hours; GDPR Art.33-34) | None | ✖ | Your organisation's process |
| **Records of processing** (PDPA s.39; GDPR Art.30) | A hash-chained, signed audit log of every episode and decision, exportable for an outsider to verify. It is evidence of what the system did, not a register of processing activities | ◐ | `delentia audit-chain verify`, `delentia audit-chain export-proof` |
| **Lawful basis, consent, notices** (PDPA s.19-24; GDPR Art.6-7, 13-14) | Not a software feature. Your organisation decides and documents them | ✖ | — |
| **Several organisations on one host** | People are separated by a namespace and default-deny routes. Their data is **not** isolated | ✖ | Do not mix organisations that distrust each other |

### Human oversight of AI (the idea behind rules such as the EU AI Act's record-keeping and human-oversight duties for high-risk systems)

| Need | Mechanism | Status |
|---|---|---|
| A human can decide before an effect happens | A, the owner's policy, signatures over the exact action or a numbered plan, autonomy modes; the model cannot sign or change the rules ([the Authority Contract](../reference/authority-contract.md)) | ✔ for actions that pass the governed loop |
| A human can stop the system | A pause switch checked before every tool call, daily money and token limits | ✔ |
| Automatic logs of what the system did | The audit chain; optional outside witnesses (git ledger, Cloudflare Worker, RFC 3161 time stamps) | ◐ tamper-evident, not tamper-proof, until a witness you do not control holds its head |
| Documented limits | [Known limitations](../KNOWN_LIMITATIONS.md), [threat model](../security/THREAT_MODEL.md) | ✔ |

Whether a given deployment is "high-risk", and which duties apply, depends on the use and on the law in force. The application dates of the EU AI Act have been the subject of proposed changes; check them before relying on any date.

## Setting it up for one country (example: Thailand)

```bash
delentia model set <your-model> --provider openai-compat --base-url https://<endpoint-in-thailand>/v1 --kind in_region --region TH --credential-env <KEY_VARIABLE_NAME>
delentia sovereignty set --region TH                  # nothing may leave Thailand
delentia sovereignty check "Call 081-234-5678"        # would this text be sent? (nothing is sent)
delentia fdia template argaware --out ~/.delentia/fdia_policy.json     # your rules for A; edit, then sign the change
```

The same steps work for any region the policy knows. A region tag names the main law of that region; it does not mean that law is satisfied.

## What is missing for an organisation (and when it would be built)

These are larger pieces of work. They start only when a real organisation asks for them (see the [roadmap](https://github.com/delentia-labs/Delentia-OS/blob/main/ROADMAP.md)):
* real data isolation between organisations;
* single sign-on and roles tied to an organisation's directory;
* keys held in an HSM or a cloud key service;
* breach detection and notification;
* automatic retention;
* an independent security assessment;
* certifications such as ISO 27001 or SOC 2 (these certify an organisation that runs a service, not a code base).

## สรุปภาษาไทย

* **หน้านี้ไม่ใช่คำแนะนำทางกฎหมาย และไม่ใช่การรับรองว่าผ่านกฎหมาย** ไม่มีส่วนใดของ Delentia ที่ได้รับการรับรองตาม PDPA, GDPR หรือ EU AI Act
* **การปฏิบัติตามกฎหมายเป็นเรื่องขององค์กรและวิธีติดตั้ง** ซอฟต์แวร์ทำได้เพียงช่วย
* **สิ่งที่มีแล้ว:**
  * นโยบายอธิปไตยข้อมูลตรวจทุกการเรียกโมเดลก่อนส่ง (ม.28–29)
  * ใช้โมเดลในประเทศได้
  * ลบข้อมูลรายบุคคลด้วยการทำลายกุญแจ โดยต้องมีลายเซ็นผู้อนุมัติ (ม.33)
  * ลายเซ็นอนุมัติและบันทึก audit แบบ hash chain ที่ลงนาม
  * มนุษย์อนุมัติก่อนเกิดผลกระทบ และหยุดระบบได้
* **อยู่ใน PR #361 (ยังไม่ออกเป็นรุ่น):**
  * ส่งออกข้อมูลรายบุคคล (ม.30–31)
  * รายงานระยะเวลาเก็บข้อมูล และการเพิกถอนแบบไม่ลบ
  * ตรวจที่อยู่หน้าเว็บที่ crawl หรือเปิดดู
* **สิ่งที่ยังไม่มี:**
  * การแจ้งเหตุละเมิด (ม.37(4))
  * ฐานทางกฎหมายและความยินยอม (เป็นหน้าที่ขององค์กร)
  * การแยกข้อมูลระหว่างองค์กร
  * การลบตามระยะเวลาแบบอัตโนมัติ
  * ใบรับรองจากหน่วยงานอิสระ
