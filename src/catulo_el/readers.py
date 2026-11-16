"""Optional LatinCy NER and legacy JAIIO gold reader."""
import csv
from pathlib import Path
from .contracts import Mention


class GoldMentionReader:
    def __init__(self, csv_path):
        self.csv_path = Path(csv_path)

    def read(self):
        with self.csv_path.open(encoding="utf-8-sig", newline="") as stream:
            for index, row in enumerate(csv.DictReader(stream), 1):
                start = int(row["char_start"]) if row["char_start"] else None
                end = int(row["char_end"]) if row["char_end"] else None
                yield Mention(f"jaiio-{index:04d}", row["poem_id"], row["mention"],
                              row["type"], "jaiio_2026_csv", start, end), row["qid"]


class LatinCyNER:
    def __init__(self, model_name="la_core_web_lg", *, allow_model_load=False, nlp=None):
        if nlp is None and not allow_model_load:
            raise ValueError("LatinCy model loading requires explicit allow_model_load")
        self.nlp = nlp
        self.model_name = model_name

    def detect(self, poem_id, text):
        if self.nlp is None:
            import spacy
            self.nlp = spacy.load(self.model_name)
        doc = self.nlp(text)
        result = []
        for index, ent in enumerate(doc.ents, 1):
            start, end = ent.start_char, ent.end_char
            context = text[max(0, start - 150):min(len(text), end + 150)]
            lemma = " ".join(token.lemma_ for token in ent).strip()
            result.append(Mention(f"{poem_id}:{index}", poem_id, ent.text, ent.label_, "latincy",
                                  start, end, context, lemma))
        return tuple(result)
