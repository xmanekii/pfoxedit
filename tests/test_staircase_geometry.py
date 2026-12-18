from pfox.support.event_artwork import staircase_steps


def test_staircase_directions_and_length():
    assert staircase_steps(160, 32, 0x20, 0x60) == tuple(
        (160-16*i, 32+16*i) for i in range(1, 6))
    assert staircase_steps(160, 32, 0x21, 0x70) == tuple(
        (160+16*i, 32+16*i) for i in range(1, 7))
    assert staircase_steps(0, 0, 0x20, 0x10) == ()
    assert staircase_steps(0, 0, 0x40, 0x60) == ()
