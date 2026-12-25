"""Executor da imagem privada que roda na GPU temporária."""
import json
import os
import sys
import time

import httpx2 as httpx
import engine


def exchange(client, method, **kwargs):
    while True:
        try:
            response = client.request(method, "batch", **kwargs)
            if response.status_code not in (409, 429, 502, 503, 504):
                response.raise_for_status()
                return response.json()
        except httpx.TransportError:
            pass
        time.sleep(3)


def run(client, name, load=engine.load):
    layer = None
    predict = None
    while True:
        batch = exchange(client, "GET")
        if batch.get("done"):
            n = batch["committed"]
            return dict(status="verified", execution=name, output_table="csv_results",
                        expected=n, confirmed=n, processed=n)
        if batch.get("wait"):
            time.sleep(1)
            continue
        try:
            if layer != batch["layer"]:
                predict = None
                layer = batch["layer"]
                predict = load(layer)
            predictions = predict(batch["texts"])
        except Exception as error:
            print(f"Falha no executor C{layer}: {type(error).__name__}", file=sys.stderr, flush=True)
            layer = None
            exchange(client, "POST", json={"ticket": batch["ticket"], "failed": True})
            continue
        exchange(client, "POST", json={"ticket": batch["ticket"], "predictions": predictions})


if __name__ == "__main__":
    name = os.environ["RADAR_GPU_CONTAINER"]
    headers = {"Authorization":"Bearer " + os.environ["CSV_TOKEN"], "X-Radar":"1", "X-Radar-Execution":name}
    with httpx.Client(base_url=os.environ["CSV_URL"], headers=headers, timeout=60) as client:
        receipt = run(client, name)
        # Bibliotecas de modelos podem escrever progresso sem encerrar a linha.
        print("\n" + json.dumps(receipt), flush=True)
