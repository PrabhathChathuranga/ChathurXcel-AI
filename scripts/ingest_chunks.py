import json, os, time, requests
from dotenv import load_dotenv

load_dotenv()
gemini_key = os.getenv('GEMINI_API_KEY')
pinecone_key = os.getenv('PINECONE_API_KEY')

idx = requests.get('https://api.pinecone.io/indexes/chathurxcel-ict', headers={'Api-Key': pinecone_key}, timeout=20).json()
host = idx['host']

rows = [json.loads(l) for l in open('data/processed_chunks/sinhala_ict_chunks.jsonl', encoding='utf-8')]
START_INDEX = 975
batch_size = 5

def batch_embed_with_retry(texts, max_retries: int = 5):
    url = f'https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-001:batchEmbedContents?key={gemini_key}'
    payload = {'requests': [{'model': 'models/gemini-embedding-001', 'content': {'parts': [{'text': t}]}} for t in texts]}
    for attempt in range(1, max_retries + 1):
        resp = requests.post(url, json=payload, timeout=60)
        if resp.status_code in (429, 500, 502, 503, 504):
            wait_s = min(120, 20 * (2 ** (attempt - 1)))
            print(f'Transient {resp.status_code} on batch attempt {attempt}/{max_retries}; waiting {wait_s}s...')
            time.sleep(wait_s)
            continue
        resp.raise_for_status()
        return [e['values'] for e in resp.json()['embeddings']]
    raise RuntimeError('Exceeded max retries for batch embedding request')

for i in range(START_INDEX, len(rows), batch_size):
    batch = rows[i:i+batch_size]
    embeddings = batch_embed_with_retry([r['text'] for r in batch])
    vectors = []
    for r, emb in zip(batch, embeddings):
        vectors.append({
            'id': r['chunk_id'],
            'values': emb,
            'metadata': {
                'source_file': r['source_file'],
                'grade': r['grade'],
                'doc_type': r['doc_type'],
                'medium': r['medium'],
                'page': r['page'],
                'text': r['text'][:1500],
            },
        })
    up = requests.post(
        f'https://{host}/vectors/upsert',
        headers={'Api-Key': pinecone_key, 'Content-Type': 'application/json'},
        json={'vectors': vectors},
        timeout=30,
    )
    up.raise_for_status()
    done_so_far = min(len(rows), i + len(batch))
    print(f'Upserted {done_so_far}/{len(rows)} chunks...')
    time.sleep(8)

print('Ingestion complete! Total chunks in dataset:', len(rows))
