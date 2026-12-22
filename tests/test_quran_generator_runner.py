import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from core.quran_generator_runner import RowwadTranslationFetcher


class TestRowwadTranslationFetcher(unittest.TestCase):
    def test_fetches_all_ayahs_from_quran_com_context_pages(self):
        responses = {
            1: [
                self._verse(1, "First ayah"),
                self._verse(2, "<p>Second <b>ayah</b></p>"),
            ],
            3: [self._verse(3, "Third ayah")],
        }

        def get(url, timeout):
            if "/_next/data/" not in url:
                return SimpleNamespace(
                    text='<script>{"buildId":"test-build"}</script>',
                    raise_for_status=Mock(),
                )
            verse_number = int(url.split("/")[-3])
            return SimpleNamespace(
                status_code=200,
                json=lambda: {
                    "pageProps": {
                        "chaptersData": {"1": {"versesCount": 3}},
                        "initialReadContext": {
                            "response": {"verses": responses[verse_number]}
                        },
                    }
                },
                raise_for_status=Mock(),
            )

        generator = SimpleNamespace(
            requests=SimpleNamespace(Session=Mock()),
            clean_translation_text=lambda text: text.replace("<p>", "")
            .replace("</p>", "")
            .replace("<b>", "")
            .replace("</b>", ""),
            strip_html=lambda text: text,
        )
        session = SimpleNamespace(get=Mock(side_effect=get))
        fetcher = RowwadTranslationFetcher(generator)

        result = fetcher.fetch(1, 868, session=session)

        self.assertEqual(result, ["1. First ayah", "2. Second ayah", "3. Third ayah"])
        self.assertEqual(session.get.call_count, 3)

    def test_fetches_translation_from_current_quran_com_verse_response(self):
        def get(url, timeout):
            if "/_next/data/" not in url:
                return SimpleNamespace(
                    text='<script>{"buildId":"test-build"}</script>',
                    raise_for_status=Mock(),
                )
            verse_number = int(url.split("/")[-3])
            return SimpleNamespace(
                status_code=200,
                json=lambda: {
                    "pageProps": {
                        "chaptersData": {"3": {"versesCount": 2}},
                        "versesResponse": {
                            "verses": [
                                {
                                    "verseKey": f"3:{verse_number}",
                                    "translations": {
                                        "resourceId": 868,
                                        "text": f"Ayah {verse_number}",
                                    },
                                }
                            ]
                        },
                    }
                },
                raise_for_status=Mock(),
            )

        generator = SimpleNamespace(
            requests=SimpleNamespace(Session=Mock()),
            clean_translation_text=lambda text: text,
            strip_html=lambda text: text,
        )
        session = SimpleNamespace(get=Mock(side_effect=get))
        fetcher = RowwadTranslationFetcher(generator)

        result = fetcher.fetch(3, 868, session=session)

        self.assertEqual(result, ["1. Ayah 1", "2. Ayah 2"])
        self.assertEqual(session.get.call_count, 3)

    def test_fails_when_quran_com_omits_a_required_ayah(self):
        generator = SimpleNamespace(
            requests=SimpleNamespace(Session=Mock()),
            clean_translation_text=lambda text: text,
            strip_html=lambda text: text,
        )

        def get(url, timeout):
            if "/_next/data/" not in url:
                return SimpleNamespace(
                    text='<script>{"buildId":"test-build"}</script>',
                    raise_for_status=Mock(),
                )
            return SimpleNamespace(
                status_code=200,
                json=lambda: {
                    "pageProps": {
                        "chaptersData": {"1": {"versesCount": 2}},
                        "initialReadContext": {
                            "response": {"verses": [self._verse(1, "Only ayah")]}
                        },
                    }
                },
                raise_for_status=Mock(),
            )

        session = SimpleNamespace(get=Mock(side_effect=get))
        fetcher = RowwadTranslationFetcher(generator)

        with self.assertRaisesRegex(RuntimeError, "ayah 2"):
            fetcher.fetch(1, 868, session=session)

    @staticmethod
    def _verse(ayah: int, text: str):
        return {
            "verseKey": f"1:{ayah}",
            "translations": [{"resourceId": 868, "text": text}],
        }


if __name__ == "__main__":
    unittest.main()
