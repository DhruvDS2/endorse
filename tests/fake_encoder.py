import math
import re
import zlib


class FakeEncoder:
    """Hashed bag of word stems: deterministic, offline, good enough to rank."""
    name = "fake-hash-128"
    stopwords = {"a", "an", "the", "and", "or", "of", "to", "in", "on", "is", "it", "for", "by", "as", "at", "be",
                 "that", "this", "with", "not", "no", "are"}

    def encode(self, texts, query=False):
        out = []
        for text in texts:
            vector = [0.0] * 128
            for word in re.findall(r"\w+", text.lower()):
                if word not in self.stopwords:
                    vector[zlib.crc32(word[:5].encode()) % 128] += 1.0
            norm = math.sqrt(sum(x * x for x in vector)) or 1.0
            out.append([x / norm for x in vector])
        return out
