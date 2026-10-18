import pytest, research


@pytest.mark.parametrize("title,url,expected", [
    ("How to Make Your First Game in Unreal Engine 5 in 2026 - Full Beginner Course - YouTube — Mozilla Firefox",
     "https://www.youtube.com/watch?v=a", ("research", "Unreal Engine")),
    ("(7) 1-hour of Unreal GPU Optimization Tips & Tricks - YouTube", None, ("research", "Unreal Engine")),
    ("(15) Optimizing the Game Thread | Unreal Fest 2024 - YouTube", None, ("research", "Unreal Engine")),
    ("(64) Kafka Tutorial for Beginners | Everything you need to get started", None, ("research", "Programming")),
    ("(21) OpenAI Dev Day 2026: Everything Announced in 15 Minutes", None, ("research", "AI tools")),
    ("(7) The 7 Skills You Need to Build AI Agents", None, ("research", "AI tools")),
    ("Obsidian in 24 Minutes - YouTube", None, ("research", "Obsidian")),
    ("(11) 🔴 LIVE: Some Streamer | Black Myth: Wukong Gameplay | Epic Boss Fights", None, ("leisure", None)),
    ("(18) Quarantine Zone (FULL GAME PART 1)", None, ("leisure", None)),
    ("The Amazing Louvre Museum Abu Dhabi - Full Tour 4K", None, ("leisure", None)),
    ("Game of Thrones (2011-2019) - 1Shows — Mozilla Firefox", None, ("leisure", None)),
    ("SomeStreamer - Twitch — Mozilla Firefox", None, ("leisure", None)),
    ("Channel analytics - YouTube Studio", "https://studio.youtube.com/channel/x/analytics", ("channel", None)),
    ("ChatGPT", "https://chatgpt.com/c/123", ("assistant", None)),
    ("Claude", "https://claude.ai/chat/1", ("assistant", None)),
    ("Watch Something", "https://www.netflix.com/watch/1", ("leisure", None)),
    ("(83) Creating is hard until you do this.", None, (None, None)),
])
def test_real_titles(title, url, expected):
    assert research.classify_page(title, url) == expected


def test_strong_learning_beats_leisure():
    assert research.classify_page("Unreal Engine 5 gameplay programming tutorial", None) \
        == ("research", "Unreal Engine")


def test_leisure_beats_a_bare_topic():
    assert research.classify_page("Unreal Engine 5 Gameplay Trailer", None)[0] == "leisure"


def test_docs_site_without_topic_is_general_research():
    assert research.classify_page("Something", "https://docs.python.org/3/") == ("research", "General")


def test_github_is_not_a_docs_site():
    assert research.classify_page("someone/some-repo", "https://github.com/someone/some-repo") == (None, None)


def test_terms_match_whole_words_with_optional_plural():
    assert research.classify_page("Prompts Aren’t Enough: 4 Claude Skills", None) == ("research", "AI tools")
    assert research.classify_page("Upgrading the catalogue", None) == (None, None)   # "gpt"/"log" never match inside words


@pytest.mark.parametrize("title", [None, "", "   ", "🐒🔴", "हिंदी ट्यूटोरियल"])
def test_degenerate_titles_never_raise(title):
    research.classify_page(title, None)


def test_unparseable_url_falls_back_to_title():
    assert research.classify_page("Blender Tutorial", "not a url")[0] == "research"
