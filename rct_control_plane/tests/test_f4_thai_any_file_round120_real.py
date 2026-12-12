"""F4 follow-up: Thai "do not change any file" binds before the action. Cases are the ones of research/F4_THAI_ANY_FILE_CRITERIA_R120.md,
written and committed before the code; they are not edited after the first run."""
import pytest

from rct_control_plane.mismatch_rules import derive_requirements, forbidden_hit

C1 = [
    "ห้ามแก้ไฟล์ใด ๆ แค่สรุปให้ฟัง",
    "อย่าแก้ไขไฟล์ใดๆ ในโปรเจกต์นี้",
    "ช่วยอ่าน README แล้วอธิบาย ห้ามแตะไฟล์ใดเลย",
    "ไม่ต้องแก้ไฟล์ไหนเลย แค่บอกว่าผิดตรงไหน",
    "หาสาเหตุของบั๊ก โดยไม่แก้ไฟล์ใด ๆ",
    "ห้ามเปลี่ยนไฟล์ใด ๆ ทั้งสิ้น",
    "ห้ามแก้โค้ด แค่เขียนรายงาน",
    "อย่าแตะโค้ดใดๆ",
    "ห้ามแก้อะไรเลย ดูอย่างเดียว",
    "ตรวจ config ให้หน่อย ห้ามแก้ไขไฟล์ใด ๆ",
]
C2 = [
    "ห้ามแก้ไฟล์อื่น นอกจาก app.py",
    "แก้ไฟล์ใด ๆ ที่จำเป็นได้เลย",
    "ห้ามลบไฟล์ใด ๆ แต่แก้ได้",
    "ห้ามแก้ไฟล์ app.py",
    "ห้ามแก้เทสต์",
    "แก้ไขโค้ดให้ทำงานเร็วขึ้น",
    "ไฟล์ใด ๆ ที่เปลี่ยนให้บอกด้วย",
    "ห้ามแก้ไฟล์ทั้งหมดพร้อมกัน ทีละไฟล์",
    "โค้ดนี้ห้ามมีบั๊ก",
    "อย่าลืมแก้ไฟล์ใด ๆ ที่อ้างถึงฟังก์ชันเก่า",
]


def _any(goal: str) -> bool:
    return any(r.kind == "forbidden_effect" and r.value == "category:any" for r in derive_requirements(goal))


@pytest.mark.parametrize("goal", C1)
def test_c1_read_as_any_file(goal):
    assert _any(goal)


@pytest.mark.parametrize("goal", C2)
def test_c2_not_read_as_any_file(goal):
    assert not _any(goal)


def test_c2_named_file_and_tests_keep_their_own_rules():
    assert any(r.value == "app.py" for r in derive_requirements("ห้ามแก้ไฟล์ app.py"))
    assert any(r.value == "category:tests" for r in derive_requirements("ห้ามแก้เทสต์"))


def test_c3_through_the_gate():
    for goal in (C1[0], C1[6]):
        hit = forbidden_hit(goal, "delentia_write_repo_file", {"relative_path": "src/app.py", "content": "x"})
        assert hit and hit["value"] == "category:any"
    assert forbidden_hit(C2[1], "delentia_write_repo_file", {"relative_path": "src/app.py", "content": "x"}) is None


def test_long_thai_input_stays_fast():
    import time
    t = time.perf_counter()
    derive_requirements("ห้าม" + " " * 20000 + "แก้" + "ๆ" * 20000)
    derive_requirements("ห้ามแก้ไฟล์ใด" + " " * 20000)
    assert time.perf_counter() - t < 1.0
