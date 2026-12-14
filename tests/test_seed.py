from notatnik.seed import load_demo_notes, seed_demo_notes


def test_demo_notes_are_valid_and_contain_hard_cases():
    demo = load_demo_notes()

    assert len(demo) >= 3
    all_text = " ".join(note["title"] + note["content"] for note in demo)
    assert "'" in all_text  # apostrof
    assert "ż" in all_text  # polskie znaki


def test_seed_adds_all_once_and_never_duplicates(repo):
    expected = len(load_demo_notes())

    first = seed_demo_notes(repo)
    second = seed_demo_notes(repo)

    assert first == expected
    assert second == 0
    assert repo.count() == expected
