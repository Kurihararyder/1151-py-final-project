import pu


def test_slots_real_formats():
    assert pu.slots("二  5、 6、 7：任垣5C306(計306)") == [(1, 13), (1, 14), (1, 15)]
    assert pu.slots("一  5：格倫108; 6、 7：格倫127") == [(0, 13), (0, 14), (0, 15)]  # 沒寫星期沿用前一段
    assert pu.slots("一  2：靜安252&lt;br&gt;五  3、 4：靜安252") == [(0, 9), (4, 10), (4, 11)]
    assert pu.slots("三 8、9、10：主顧316") == [(2, 16), (2, 17), (2, 18)]  # 第 10 節 18:05
    assert pu.slots("") == []
