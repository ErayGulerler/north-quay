"""Rank the authorized case wording with normalized Titan V2 vectors."""
import json
import math
import os
from http.client import HTTPSConnection

QUERY = "Delay in start-up, customer service and specified physical damage. Applicable DSU wording and endorsements."
ROUTER_MODEL = "amazon/titan-embed-text-v2"


def rank_openrouter(passages):
    from store import Problem

    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        raise Problem(503, "Configure OPENROUTER_API_KEY for Titan retrieval.")
    inputs = [QUERY, *passages.values()]
    payload = {"model": ROUTER_MODEL, "input": inputs, "dimensions": 256, "encoding_format": "float"}
    connection = HTTPSConnection("openrouter.ai", timeout=12)
    try:
        connection.request("POST", "/api/v1/embeddings", json.dumps(payload).encode(),
                           {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise Problem(503, f"OpenRouter Titan returned HTTP {response.status}.")
        result = json.load(response)
    finally:
        connection.close()
    if result.get("model") not in (ROUTER_MODEL, "amazon.titan-embed-text-v2:0"):
        raise Problem(502, "Unexpected OpenRouter embedding model.")
    vectors = {}
    for row in result["data"]:
        index, vector = row["index"], row["embedding"]
        if type(index) is not int or index in vectors or len(vector) != 256:
            raise Problem(502, "Invalid Titan embedding response.")
        if not all(type(x) in (float, int) and math.isfinite(x) for x in vector):
            raise Problem(502, "Invalid Titan embedding values.")
        norm = math.hypot(*vector)
        if not norm or not math.isfinite(norm):
            raise Problem(502, "Invalid Titan vector norm.")
        vectors[index] = [x / norm for x in vector]
    if set(vectors) != set(range(len(inputs))):
        raise Problem(502, "Incomplete Titan embedding batch.")
    scores = {ref: sum(a*b for a,b in zip(vectors[0], vectors[i], strict=True))
              for i,ref in enumerate(passages, 1)}
    return sorted(scores, key=scores.get, reverse=True)


def rank_wording(passages, region):
    import boto3
    from botocore.config import Config

    client = boto3.client("bedrock-runtime", region_name=region,
                          config=Config(connect_timeout=3, read_timeout=8, retries={"total_max_attempts": 1}))

    def embed(text):
        response = client.invoke_model(modelId="amazon.titan-embed-text-v2:0", contentType="application/json",
                                       body=json.dumps({"inputText": text, "dimensions": 256, "normalize": True}))
        with response["body"] as stream:
            vector = json.load(stream)["embedding"]
        if len(vector) != 256:
            raise ValueError("Unexpected Titan embedding dimension")
        return vector

    query = embed(QUERY)
    scores = {}
    for ref, text in passages.items():
        scores[ref] = sum(a*b for a,b in zip(query, embed(text), strict=True))
    return sorted(scores, key=scores.get, reverse=True)
