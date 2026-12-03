import unittest

from discord_music_bot.formatting import format_duration, normalize_query


class FormatDurationTests(unittest.TestCase):
    def test_formats_minutes_and_seconds(self) -> None:
        self.assertEqual(format_duration(125), "2:05")

    def test_formats_hours(self) -> None:
        self.assertEqual(format_duration(3_661), "1:01:01")

    def test_handles_missing_and_negative_values(self) -> None:
        self.assertEqual(format_duration(None), "N/A")
        self.assertEqual(format_duration(-10), "0:00")


class NormalizeQueryTests(unittest.TestCase):
    def test_preserves_urls(self) -> None:
        url = "https://example.com/audio"
        self.assertEqual(normalize_query(url), url)

    def test_builds_single_result_search(self) -> None:
        self.assertEqual(normalize_query("  lo-fi beats  "), "ytsearch1:lo-fi beats")

    def test_rejects_empty_queries(self) -> None:
        with self.assertRaises(ValueError):
            normalize_query("   ")


if __name__ == "__main__":
    unittest.main()
