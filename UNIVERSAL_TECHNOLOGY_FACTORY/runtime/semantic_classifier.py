"""Model-backed multilingual semantic classification for UF M01.

The classifier uses a locally provisioned, digest-verified multilingual E5
embedding model. It fails closed when the model or runtime is unavailable;
lexical heuristics are never promoted to semantic classifications.
"""
from __future__ import annotations

import hashlib
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

MODEL_NAME = "UF/multilingual-e5-small-qint8-avx2"
MODEL_REPOSITORY = "deepfile/multilingual-e5-small-onnx-qint8"
MODEL_REVISION = "953f3cb"
MODEL_SHA256 = "7486bedf9a52c6bab73586272c5bdc866ac077a77d6aac4ff1d8f3bdb02c7610"
TOKENIZER_SHA256 = "cd98e5698b201ba914efb8c18b6709fa8735ab71dcad8d2b431e52e8bf68d932"
EMBEDDING_DIMENSION = 384
MINIMUM_SCORE = 0.42
MINIMUM_MARGIN = 0.035

INTENT_PROTOTYPES = {
    "CREATE": [
        "Create, build, manufacture or develop a new digital product or system.",
        "Construir, crear o fabricar un producto tecnológico desde cero.",
        "Implement a new application, service, component or artifact.",
    ],
    "VALIDATE": [
        "Check whether a product meets requirements by running tests and verifying evidence.",
        "Validar y comprobar que un sistema cumple criterios de aceptación mediante pruebas.",
        "Audit an artifact and confirm correctness against a specification.",
    ],
    "TRANSFORM": [
        "Convert or modify an existing artifact into another format or representation.",
        "Transformar, convertir, redimensionar o normalizar un archivo existente.",
        "Change media or data from one representation to another.",
    ],
    "INTEGRATE": [
        "Connect multiple components into a functioning combined system.",
        "Integrar componentes, conectar servicios y resolver compatibilidad entre interfaces.",
        "Assemble independent modules so they work together.",
    ],
    "DIAGNOSE": [
        "Find the root cause of a failure and repair the defective component.",
        "Diagnosticar un error, identificar su causa raíz y reparar el sistema.",
        "Debug a failing application and propose executable corrections.",
    ],
    "TRAIN": [
        "Train or fine-tune a machine learning model using data.",
        "Entrenar o ajustar un modelo de aprendizaje automático con un conjunto de datos.",
        "Fit model parameters and evaluate predictive performance.",
    ],
    "ANALYZE": [
        "Inspect or analyze existing data, code, logs or documents.",
        "Analizar, inspeccionar o perfilar datos, código, registros o documentos.",
        "Extract findings and metrics from an existing artifact.",
    ],
    "DEPLOY": [
        "Provision and release a system into a target runtime environment.",
        "Desplegar, aprovisionar o publicar un servicio en un entorno de ejecución.",
        "Launch an application or infrastructure in production.",
    ],
}

FAMILY_PROTOTYPES = {
    "F01": [
        "Build or boot an operating system, kernel, root filesystem or initramfs.",
        "Construir un sistema operativo Linux, su kernel, sistema de archivos raíz y proceso de arranque.",
        "Create a bootable operating system image and startup environment.",
    ],
    "F02": [
        "Develop software applications, source code, command line tools or libraries.",
        "Desarrollar programas, aplicaciones, bibliotecas, servicios y herramientas de software.",
        "Build a Python application, API, CLI or reusable software package.",
    ],
    "F03": [
        "Train or deploy artificial intelligence and machine learning models.",
        "Entrenar modelos de inteligencia artificial, redes neuronales y clasificadores.",
        "Create a predictive model using machine learning algorithms and training data.",
    ],
    "F04": [
        "Build intelligent agents that select and invoke authorized tools to complete tasks.",
        "Crear agentes que planifican acciones y utilizan herramientas para cumplir objetivos.",
        "Implement an agent workflow with tool calls, state and controlled execution.",
    ],
    "F05": [
        "Create a chatbot or conversational dialogue system for interacting with users.",
        "Desarrollar un chatbot o asistente conversacional que responde mensajes.",
        "Build a dialogue interface that manages user turns and conversation state.",
    ],
    "F06": [
        "Ingest, validate, transform and profile datasets, databases or knowledge repositories.",
        "Procesar conjuntos de datos, bases de datos, repositorios y sistemas de conocimiento.",
        "Create a data pipeline or structured knowledge base from source records.",
    ],
    "F07": [
        "Design a programming language, grammar, interpreter or language runtime.",
        "Diseñar un lenguaje de programación, su gramática, intérprete y runtime.",
        "Create a tokenizer, parser or language specification for source code.",
    ],
    "F08": [
        "Provision infrastructure, containers, cloud services, networks and compute resources.",
        "Configurar infraestructura, contenedores, redes y servicios de computación.",
        "Create a Docker or Kubernetes deployment topology and resource configuration.",
    ],
    "F09": [
        "Assess cybersecurity risks, scan vulnerabilities and inspect software supply chains.",
        "Analizar seguridad informática, detectar vulnerabilidades y evaluar amenazas.",
        "Perform security scanning, threat modeling and secret detection on source code.",
    ],
    "F10": [
        "Create structured documents, reports, PDFs, technical manuals or publications.",
        "Elaborar documentos, informes, manuales técnicos y publicaciones.",
        "Generate a document with sections, citations, references and formatted content.",
    ],
    "F11": [
        "Automate processes with event triggers, scheduled actions and workflow execution.",
        "Automatizar procesos mediante eventos, disparadores y flujos de trabajo.",
        "Build an event-driven automation that executes predefined steps.",
    ],
    "F12": [
        "Combine multiple independently developed components into one composite product.",
        "Integrar varios componentes, servicios y contratos en un producto compuesto.",
        "Assemble APIs, connectors and modules into a compatible integrated system.",
    ],
    "F13": [
        "Design electronic hardware, circuits, devices and bills of materials.",
        "Diseñar hardware, circuitos electrónicos, dispositivos y listas de materiales.",
        "Create a component inventory, electronic board design or manufacturing BOM.",
    ],
    "F14": [
        "Create or process multimedia assets including images, audio and video.",
        "Crear, editar o procesar imágenes, sonido, audio y contenido audiovisual.",
        "Render or transform visual media, sound recordings, animations or video.",
    ],
}


class SemanticClassifierError(RuntimeError):
    """Raised when semantic inference cannot be established safely."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _model_directory() -> Path:
    configured = os.environ.get("UF_M01_MODEL_DIR", "").strip()
    if not configured:
        raise SemanticClassifierError(
            "UF_M01_MODEL_DIR is not configured; semantic classification is unavailable"
        )
    root = Path(configured).expanduser()
    if root.is_symlink() or not root.is_dir():
        raise SemanticClassifierError("M01 model directory must be a regular provisioned directory")
    root = root.resolve()
    model_file = root / "onnx" / "model_quint8_avx2.onnx"
    tokenizer_file = root / "tokenizer.json"
    if model_file.is_symlink() or tokenizer_file.is_symlink():
        raise SemanticClassifierError("M01 model assets must not be symbolic links")
    if not model_file.is_file() or not tokenizer_file.is_file():
        raise SemanticClassifierError("M01 ONNX model or tokenizer is missing")
    if model_file.stat().st_size > 125_000_000 or tokenizer_file.stat().st_size > 20_000_000:
        raise SemanticClassifierError("M01 model assets exceed their bounded size limits")
    if _sha256(model_file) != MODEL_SHA256:
        raise SemanticClassifierError("M01 ONNX model SHA-256 does not match the pinned artifact")
    if _sha256(tokenizer_file) != TOKENIZER_SHA256:
        raise SemanticClassifierError("M01 tokenizer SHA-256 does not match the pinned artifact")
    return root


@lru_cache(maxsize=1)
def _load_model(model_dir: str):
    try:
        from fastembed import TextEmbedding
        from fastembed.common.model_description import ModelSource, PoolingType
    except ImportError as exc:
        raise SemanticClassifierError(
            "FastEmbed is required for M01; install the pinned semantic runtime"
        ) from exc

    registered = {item["model"].lower() for item in TextEmbedding.list_supported_models()}
    if MODEL_NAME.lower() not in registered:
        TextEmbedding.add_custom_model(
            model=MODEL_NAME,
            pooling=PoolingType.MEAN,
            normalization=True,
            sources=ModelSource(hf=MODEL_REPOSITORY),
            dim=EMBEDDING_DIMENSION,
            model_file="onnx/model_quint8_avx2.onnx",
            additional_files=[
                "tokenizer.json",
                "tokenizer_config.json",
                "config.json",
                "special_tokens_map.json",
            ],
            description="UF pinned multilingual E5 small INT8 semantic classifier",
            license="MIT",
            size_in_gb=0.118,
        )
    try:
        return TextEmbedding(
            model_name=MODEL_NAME,
            specific_model_path=model_dir,
            threads=1,
            cuda=False,
            enable_cpu_mem_arena=False,
            max_batch_tokens=128,
        )
    except Exception as exc:
        raise SemanticClassifierError(f"could not initialize pinned M01 embedding model: {exc}") from exc


@lru_cache(maxsize=1)
def _prototype_vectors(model_dir: str):
    model = _load_model(model_dir)
    intent_rows = [
        (category, text)
        for category, descriptions in INTENT_PROTOTYPES.items()
        for text in descriptions
    ]
    family_rows = [
        (category, text)
        for category, descriptions in FAMILY_PROTOTYPES.items()
        for text in descriptions
    ]
    rows = intent_rows + family_rows
    documents = [f"passage: {text}" for _, text in rows]
    try:
        vectors = list(model.embed(documents, batch_size=4))
    except Exception as exc:
        raise SemanticClassifierError(f"M01 prototype embedding failed: {exc}") from exc
    if len(vectors) != len(rows) or any(len(vector) != EMBEDDING_DIMENSION for vector in vectors):
        raise SemanticClassifierError("M01 embedding model returned an invalid prototype vector set")
    intent_vectors = {}
    family_vectors = {}
    cursor = 0
    for category, _ in intent_rows:
        intent_vectors.setdefault(category, []).append(vectors[cursor])
        cursor += 1
    for category, _ in family_rows:
        family_vectors.setdefault(category, []).append(vectors[cursor])
        cursor += 1
    return intent_vectors, family_vectors


def _dot(left: Any, right: Any) -> float:
    if len(left) != EMBEDDING_DIMENSION or len(right) != EMBEDDING_DIMENSION:
        raise SemanticClassifierError("M01 embedding dimension mismatch")
    return sum(float(a) * float(b) for a, b in zip(left, right))


def _rank(query_vector: Any, prototypes: dict[str, list[Any]]) -> list[dict[str, Any]]:
    ranked = []
    for category, vectors in prototypes.items():
        scores = sorted((_dot(query_vector, vector) for vector in vectors), reverse=True)
        score = sum(scores[:2]) / min(2, len(scores))
        ranked.append({"category": category, "confidence": round(score, 6)})
    ranked.sort(key=lambda item: (-item["confidence"], item["category"]))
    if not ranked:
        raise SemanticClassifierError("M01 semantic prototype registry is empty")
    return ranked


def classify_request(request: str) -> dict[str, Any]:
    """Classify a request with multilingual sentence embeddings and cosine similarity."""
    if not isinstance(request, str) or not request.strip():
        raise SemanticClassifierError("M01 request must be non-empty text")
    if len(request) > 16384:
        raise SemanticClassifierError("M01 request exceeds 16384 characters")
    model_dir = _model_directory()
    model = _load_model(str(model_dir))
    intent_prototypes, family_prototypes = _prototype_vectors(str(model_dir))
    try:
        query_vectors = list(model.embed([f"query: {request.strip()}"], batch_size=1))
    except Exception as exc:
        raise SemanticClassifierError(f"M01 request embedding failed: {exc}") from exc
    if len(query_vectors) != 1 or len(query_vectors[0]) != EMBEDDING_DIMENSION:
        raise SemanticClassifierError("M01 request embedding has an invalid shape")

    intent_ranked = _rank(query_vectors[0], intent_prototypes)
    family_ranked = _rank(query_vectors[0], family_prototypes)

    def accepted(ranked: list[dict[str, Any]]) -> bool:
        return (
            ranked[0]["confidence"] >= MINIMUM_SCORE
            and (len(ranked) == 1 or ranked[0]["confidence"] - ranked[1]["confidence"] >= MINIMUM_MARGIN)
        )

    intent_ok = accepted(intent_ranked)
    family_ok = accepted(family_ranked)
    status = "SEMANTIC_CLASSIFIED" if intent_ok and family_ok else (
        "AMBIGUOUS" if intent_ranked[0]["confidence"] >= MINIMUM_SCORE
        and family_ranked[0]["confidence"] >= MINIMUM_SCORE else "UNCLASSIFIED"
    )
    return {
        "intent_candidates": intent_ranked[:3],
        "family_candidates": family_ranked[:3],
        "classification_status": status,
        "classification_method": "MULTILINGUAL_SENTENCE_EMBEDDINGS_COSINE",
        "semantic_model": {
            "repository": MODEL_REPOSITORY,
            "revision": MODEL_REVISION,
            "model_sha256": MODEL_SHA256,
            "tokenizer_sha256": TOKENIZER_SHA256,
            "embedding_dimension": EMBEDDING_DIMENSION,
            "runtime": "FastEmbed/ONNX-CPU",
            "quantization": "QUINT8_AVX2",
        },
        "thresholds": {
            "minimum_similarity": MINIMUM_SCORE,
            "minimum_top_two_margin": MINIMUM_MARGIN,
        },
    }
