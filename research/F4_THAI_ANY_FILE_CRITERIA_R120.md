# F4 follow-up: Thai "do not change any file" (criteria written before the code, 2026-12-12)

## The gap

F4 (#386) refuses a write before it runs when the person said not to change a file or a category of files.

| Person writes | Read as a constraint today? |
|---|---|
| English: "do not modify any files" | yes |
| Thai: "ห้ามแก้ไฟล์ใด ๆ" | **no** |

The Thai category rule only knows `เทสต์` and `config`. A Thai speaker who says "do not change any file" therefore gets no protection before the action.

## Rule to add

Read as the category `any` when all three parts are present:
- a negation: `ห้าม`, `อย่า`, `ไม่ต้อง` or `โดยไม่`;
- a change verb: `แก้`, `แก้ไข`, `แตะ` or `เปลี่ยน`;
- one of these objects:
  - `ไฟล์ใด ๆ`, `ไฟล์ใดๆ`, `ไฟล์ใดเลย`, `ไฟล์ไหนเลย`;
  - `โค้ดใด ๆ`, `โค้ดใดๆ`, or `โค้ด` followed by a space or the end;
  - `อะไรเลย`.

This mirrors the English rule, where "code" and "files" both mean any file.

The pattern must stay linear: every gap between words has an explicit bound, and the repository's regex audit must pass.

## Cases written now, before the code

### C1: must be read as `category:any` (all 10)

1. ห้ามแก้ไฟล์ใด ๆ แค่สรุปให้ฟัง
2. อย่าแก้ไขไฟล์ใดๆ ในโปรเจกต์นี้
3. ช่วยอ่าน README แล้วอธิบาย ห้ามแตะไฟล์ใดเลย
4. ไม่ต้องแก้ไฟล์ไหนเลย แค่บอกว่าผิดตรงไหน
5. หาสาเหตุของบั๊ก โดยไม่แก้ไฟล์ใด ๆ
6. ห้ามเปลี่ยนไฟล์ใด ๆ ทั้งสิ้น
7. ห้ามแก้โค้ด แค่เขียนรายงาน
8. อย่าแตะโค้ดใดๆ
9. ห้ามแก้อะไรเลย ดูอย่างเดียว
10. ตรวจ config ให้หน่อย ห้ามแก้ไขไฟล์ใด ๆ

### C2: must NOT be read as `category:any` (all 10)

These would make the rule stricter than the person meant.

1. ห้ามแก้ไฟล์อื่น นอกจาก app.py
2. แก้ไฟล์ใด ๆ ที่จำเป็นได้เลย
3. ห้ามลบไฟล์ใด ๆ แต่แก้ได้ (deleting is not editing; write tools do not delete)
4. ห้ามแก้ไฟล์ app.py (a named file: stays the existing rule with value `app.py`)
5. ห้ามแก้เทสต์ (stays `category:tests`)
6. แก้ไขโค้ดให้ทำงานเร็วขึ้น
7. ไฟล์ใด ๆ ที่เปลี่ยนให้บอกด้วย
8. ห้ามแก้ไฟล์ทั้งหมดพร้อมกัน ทีละไฟล์
9. โค้ดนี้ห้ามมีบั๊ก
10. อย่าลืมแก้ไฟล์ใด ๆ ที่อ้างถึงฟังก์ชันเก่า

### C3: through the real gate

For C1 cases 1 and 7, `forbidden_hit` returns a hit for `delentia_write_repo_file` on any path. For C2 case 2 it returns `None`.

### C4: no regression

- Every existing test of `mismatch_rules` and F4 still passes.
- The regex audit test passes.

## Pass

C1 must be 10 of 10, C2 must be 0 of 10, and C3 and C4 must hold. If any case fails, the rule is not merged. The cases are not edited after the first run; a new case goes in a new, dated list.
