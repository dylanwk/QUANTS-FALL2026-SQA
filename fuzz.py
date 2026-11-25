'''
fuzz.py - simple fuzzer for 10 SliKube methods (activity 4.a)

Calls each method with random and malformed inputs and records every
exception. A fixed seed makes runs repeatable.

Run: python fuzz.py   ->  writes fuzz-crashes.csv
'''
import contextlib
import csv
import io
import os
import random
import tempfile

import parser
import scanner

SEED = 6710
CASES = 400

BAD_STRINGS = ['', ' ', '\n', '\x00', 'None', 'NaN', '-1', '9' * 400, '%s%n',
               '../../etc/passwd', '😀🔥', '田中さん', 'a' * 10000,
               'password', 'secret', 'kind', 'apiVersion', '---', ':', '&a *a']


# ---------- input generators

def random_value():
    return random.choice(BAD_STRINGS + [0, -1, 2**63, float('nan'), None, True, b'\xff', [], {}])

def random_key():
    # YAML allows non-string keys, which the parser code doesn't expect
    return random.choice(BAD_STRINGS + [1, None, 3.14, True, ('a', 1)])

def random_structure(depth=0):
    if depth > 3 or random.random() < 0.3:
        return random_value()
    if random.random() < 0.5:
        return {random_key(): random_structure(depth + 1) for _ in range(random.randint(0, 3))}
    return [random_structure(depth + 1) for _ in range(random.randint(0, 3))]

def deep_nest(n):
    obj = 'leaf'
    for i in range(n):
        obj = {'k%d' % i: obj} if i % 2 else [obj]
    return obj

def random_data():
    # 1 in 20 inputs is very deeply nested, to test the recursive functions
    return deep_nest(5000) if random.random() < 0.05 else random_structure()

def random_doc_list():
    return [random_data() for _ in range(random.randint(1, 3))]

SAMPLE_YAML = 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: demo\ndata:\n  password: hunter22\n'
YAML_PIECES = ['\n? [a, b]\n: v\n', '\nk: &a [*a]\n', '\nk: v\nk: w\n', '\n- ', '\n---\n']

def random_yaml():
    # insert a few bad strings or YAML pieces at random spots in a valid file
    text = SAMPLE_YAML
    for _ in range(random.randint(1, 3)):
        pos = random.randint(0, len(text))
        text = text[:pos] + random.choice(BAD_STRINGS + YAML_PIECES)[:200] + text[pos:]
    return text

EMPTY_DIR = tempfile.mkdtemp()

def random_dir():
    return random.choice(['', '/nonexistent', EMPTY_DIR])


# ---------- wrappers

def load_yaml_text(text):
    fd, path = tempfile.mkstemp(suffix='.yaml')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text)
        return parser.loadMultiYAML(path)
    finally:
        os.remove(path)

TARGETS = [
    ('parser.keyMiner',                lambda d: parser.keyMiner(d, 'secret'),       random_data),
    ('parser.getKeyRecursively',       lambda d: parser.getKeyRecursively(d, []),    random_data),
    ('parser.getValuesRecursively',    lambda d: list(parser.getValuesRecursively(d)), random_data),
    ('parser.getValsFromKey',          lambda d: parser.getValsFromKey(d, 'kind', []), random_data),
    ('parser.getSingleDict4MultiDocs', parser.getSingleDict4MultiDocs,               random_doc_list),
    ('parser.find_json_path_keys',     parser.find_json_path_keys,                   random_data),
    ('parser.loadMultiYAML',           load_yaml_text,                               random_yaml),
    ('scanner.checkIfValidSecret',     scanner.checkIfValidSecret,                   random_value),
    ('scanner.scanForSecrets',         scanner.scanForSecrets,                       random_data),
    ('scanner.runScanner',             scanner.runScanner,                           random_dir),
]


# ---------- fuzzing loop

def safe_repr(obj):
    try:
        return repr(obj)[:200]
    except RecursionError:
        return '<deeply nested input>'

def main():
    random.seed(SEED)
    crashes = []
    seen = set()
    for name, func, make_input in TARGETS:
        count = 0
        for case in range(CASES):
            data = make_input()
            try:
                with contextlib.redirect_stdout(io.StringIO()):   # hide the target's print() output
                    func(data)
            except Exception as e:
                count += 1
                key = (name, type(e).__name__, str(e))
                if key not in seen:                               # only keep the first of each crash
                    seen.add(key)
                    crashes.append([name, type(e).__name__, str(e)[:200], safe_repr(data), case])
        print('%-32s %3d crashing cases out of %d' % (name, count, CASES))

    with open('fuzz-crashes.csv', 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['target', 'exception', 'message', 'input', 'case'])
        writer.writerows(crashes)
    print('%d unique crashes written to fuzz-crashes.csv' % len(crashes))

if __name__ == '__main__':
    main()