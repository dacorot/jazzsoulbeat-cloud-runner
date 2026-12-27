"""Phrase boundaries for portrait captions. Keep the original transcript."""
from functools import lru_cache

def groups(text):
    words = text.split()
    weak = set('a an the in on with and to at for or of by from into his her their'.split())

    @lru_cache(None)
    def best(i):
        if i == len(words):
            return 0, []
        options = []
        for j in range(i+1, min(len(words), i+7)+1):
            part = ' '.join(words[i:j])
            if len(part) > 35 and j > i+1:
                break
            cost, tail = best(j)
            cost += 10 + ((len(part)-26)/6)**2
            if j < len(words):
                cost += 35*(words[j-1].lower() in weak)
                cost -= 7*part.endswith(',')
            options.append((cost, [part]+tail))
        return min(options)
    return best(0)[1]

def timed(parts, start, end):
    total = sum(map(len, parts))
    offset = 0
    for part in parts:
        left = start+(end-start)*offset/total
        offset += len(part)
        yield left, start+(end-start)*offset/total, part

def wrap(caption, width):
    if width(caption) <= 444:
        return [caption]
    words = caption.split()
    pairs = [(' '.join(words[:i]), ' '.join(words[i:])) for i in range(1,len(words))]
    if not pairs:
        return [caption]
    return list(min(pairs, key=lambda pair:max(map(width,pair))))
