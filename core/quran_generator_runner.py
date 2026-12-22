from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from typing import Any


ROWWAD_TRANSLATION_ID = 868
ROWWAD_TRANSLATION_NAME = "Uzbek Translation - Rowwad Translation Center"
QURAN_COM_URL = "https://quran.com"
_BUILD_ID = re.compile(r'"buildId"\s*:\s*"([^"]+)"')


class RowwadTranslationFetcher:
    def __init__(self, generator: Any):
        self.generator = generator
        self.build_id: str | None = None

    def fetch(
        self,
        surah: int,
        translation_id: int,
        clean: bool = True,
        add_numbers: bool = True,
        session: Any = None,
    ) -> list[str]:
        if translation_id != ROWWAD_TRANSLATION_ID:
            raise ValueError(f"Unsupported translation ID: {translation_id}")

        session = session or self.generator.requests.Session()
        texts: dict[int, str] = {}
        verse_number = 1
        verse_count: int | None = None

        while verse_count is None or verse_number <= verse_count:
            requested_verse = verse_number
            page = self._verse_page(surah, verse_number, session)
            page_props = page.get("pageProps")
            if not isinstance(page_props, dict):
                raise RuntimeError("Quran.com returned an invalid translation page.")

            if verse_count is None:
                chapter = page_props.get("chaptersData", {}).get(str(surah), {})
                verse_count = chapter.get("versesCount")
                if not isinstance(verse_count, int) or verse_count < 1:
                    raise RuntimeError(
                        f"Quran.com did not provide the verse count for surah {surah}."
                    )

            verse_response = page_props.get("versesResponse")
            if isinstance(verse_response, dict):
                context = verse_response.get("verses", [])
            else:
                read_context = page_props.get("initialReadContext")
                response = (
                    read_context.get("response")
                    if isinstance(read_context, dict)
                    else None
                )
                context = response.get("verses", []) if isinstance(response, dict) else []
            if not isinstance(context, list):
                context = []
            for verse in context:
                if not isinstance(verse, dict):
                    continue
                verse_key = verse.get("verseKey", "")
                if not isinstance(verse_key, str):
                    continue
                try:
                    chapter_number, ayah_number = map(int, verse_key.split(":"))
                except (TypeError, ValueError):
                    continue
                if chapter_number != surah or not 1 <= ayah_number <= verse_count:
                    continue

                translations = verse.get("translations", [])
                if isinstance(translations, dict):
                    translations = [translations]
                elif not isinstance(translations, list):
                    translations = []
                translation = next(
                    (
                        item
                        for item in translations
                        if isinstance(item, dict)
                        if str(item.get("resourceId")) == str(ROWWAD_TRANSLATION_ID)
                    ),
                    None,
                )
                if translation is not None and isinstance(translation.get("text"), str):
                    texts[ayah_number] = translation["text"]

            if requested_verse not in texts:
                raise RuntimeError(
                    "Quran.com did not return Rowwad translation text "
                    f"for surah {surah}, ayah {requested_verse}."
                )
            while verse_number in texts:
                verse_number += 1

        result = []
        for ayah_number in range(1, verse_count + 1):
            raw_text = texts.get(ayah_number)
            if raw_text is None:
                raise RuntimeError(
                    f"Missing Rowwad translation text for surah {surah}, ayah {ayah_number}."
                )
            text = (
                self.generator.clean_translation_text(raw_text)
                if clean
                else self.generator.strip_html(raw_text)
            )
            if add_numbers:
                text = f"{ayah_number}. {text}"
            result.append(text)
        return result

    def _verse_page(self, surah: int, verse: int, session: Any) -> dict[str, Any]:
        if self.build_id is None:
            self._refresh_build_id(session)

        url = (
            f"{QURAN_COM_URL}/_next/data/{self.build_id}/"
            f"{surah}/{verse}/translations/{ROWWAD_TRANSLATION_ID}.json"
        )
        response = session.get(url, timeout=30)
        if response.status_code == 404:
            self._refresh_build_id(session)
            url = (
                f"{QURAN_COM_URL}/_next/data/{self.build_id}/"
                f"{surah}/{verse}/translations/{ROWWAD_TRANSLATION_ID}.json"
            )
            response = session.get(url, timeout=30)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise RuntimeError("Quran.com returned an invalid translation response.")
        return payload

    def _refresh_build_id(self, session: Any) -> None:
        response = session.get(
            f"{QURAN_COM_URL}/1/1/translations/{ROWWAD_TRANSLATION_ID}",
            timeout=30,
        )
        response.raise_for_status()
        match = _BUILD_ID.search(response.text)
        if match is None:
            raise RuntimeError("Could not determine Quran.com translation page version.")
        self.build_id = match.group(1)


def load_generator(script_path: Path):
    if not script_path.is_file():
        raise FileNotFoundError(f"Quran subtitle generator not found: {script_path}")
    spec = importlib.util.spec_from_file_location("quran_srt_generator_rowwad", script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load Quran subtitle generator: {script_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("Expected the external Quran generator script path.")

    script_path = Path(sys.argv[1])
    generator = load_generator(script_path)
    original_find_translation_id = generator.find_translation_id
    original_fetch_translation = generator.fetch_translation_qurancom
    fetcher = RowwadTranslationFetcher(generator)

    def find_translation_id(translator_query: str, session: Any = None):
        if str(translator_query).strip() == str(ROWWAD_TRANSLATION_ID):
            return ROWWAD_TRANSLATION_ID, ROWWAD_TRANSLATION_NAME, "Uzbek"
        return original_find_translation_id(translator_query, session=session)

    def fetch_translation(
        surah: int,
        translation_id: int,
        clean: bool = True,
        add_numbers: bool = True,
        session: Any = None,
    ):
        if translation_id == ROWWAD_TRANSLATION_ID:
            return fetcher.fetch(
                surah,
                translation_id,
                clean=clean,
                add_numbers=add_numbers,
                session=session,
            )
        return original_fetch_translation(
            surah,
            translation_id,
            clean=clean,
            add_numbers=add_numbers,
            session=session,
        )

    setattr(generator, "find_translation_id", find_translation_id)
    setattr(generator, "fetch_translation_qurancom", fetch_translation)
    sys.argv = [str(script_path), *sys.argv[2:]]
    generator.main()


if __name__ == "__main__":
    main()
