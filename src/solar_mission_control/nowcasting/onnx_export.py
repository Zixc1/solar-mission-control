"""Minimal zero-dependency ONNX opset-13 binary exporter for Dst nowcast models."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import numpy as np


def _varint(val: int) -> bytes:
    out = bytearray()
    v = int(val)
    while True:
        byte = v & 0x7F
        v >>= 7
        if v:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            break
    return bytes(out)


def _tag(field_no: int, wire_type: int) -> bytes:
    return _varint((field_no << 3) | wire_type)


def _field_int(field_no: int, val: int) -> bytes:
    return _tag(field_no, 0) + _varint(val)


def _field_bytes(field_no: int, payload: bytes) -> bytes:
    return _tag(field_no, 2) + _varint(len(payload)) + payload


def _field_str(field_no: int, text: str) -> bytes:
    return _field_bytes(field_no, text.encode("utf-8"))


def _tensor_proto_f32(name: str, arr: np.ndarray) -> bytes:
    f32 = np.asarray(arr, dtype="<f4")
    parts = bytearray()
    for d in f32.shape:
        parts.extend(_field_int(1, int(d)))
    parts.extend(_field_int(2, 1))  # TensorProto.FLOAT = 1
    parts.extend(_field_str(8, name))
    parts.extend(_field_bytes(9, f32.tobytes(order="C")))
    return bytes(parts)


def _value_info_f32(name: str, dims: Sequence[int | str]) -> bytes:
    shape_parts = bytearray()
    for d in dims:
        if isinstance(d, int):
            dim_msg = _field_int(1, d)
        else:
            dim_msg = _field_str(2, str(d))
        shape_parts.extend(_field_bytes(1, dim_msg))
    tensor_type = _field_int(1, 1) + _field_bytes(2, bytes(shape_parts))
    type_proto = _field_bytes(1, tensor_type)
    return _field_str(1, name) + _field_bytes(2, type_proto)


def _node_proto(op_type: str, inputs: Sequence[str], outputs: Sequence[str], name: str = "") -> bytes:
    parts = bytearray()
    for inp in inputs:
        parts.extend(_field_str(1, inp))
    for out in outputs:
        parts.extend(_field_str(2, out))
    if name:
        parts.extend(_field_str(3, name))
    parts.extend(_field_str(4, op_type))
    return bytes(parts)


def _wrap_model(graph_bytes: bytes) -> bytes:
    opset = _field_str(1, "") + _field_int(2, 13)
    parts = bytearray()
    parts.extend(_field_int(1, 7))  # ir_version = 7
    parts.extend(_field_str(2, "solar-mission-control"))
    parts.extend(_field_str(3, "6.2.0"))
    parts.extend(_field_bytes(7, graph_bytes))
    parts.extend(_field_bytes(8, opset))
    return bytes(parts)


def _write_atomic(dest: Path, payload: bytes) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    tmp.write_bytes(payload)
    tmp.replace(dest)
    return dest


def export_linear_dst_onnx(
    weights: Sequence[float],
    bias: float,
    output_path: str | Path,
    *,
    input_name: str = "features",
    output_name: str = "dst_nt",
) -> Path:
    """Export a linear Dst model (y = x @ W + b) to ONNX opset-13 binary format."""
    w_vec = np.asarray(list(weights), dtype="<f4").reshape(-1, 1)
    b_vec = np.asarray([float(bias)], dtype="<f4")
    in_dim = int(w_vec.shape[0])

    nodes = [
        _node_proto("MatMul", [input_name, "W"], ["mm_out"], name="matmul_0"),
        _node_proto("Add", ["mm_out", "B"], [output_name], name="add_0"),
    ]
    initializers = [
        _tensor_proto_f32("W", w_vec),
        _tensor_proto_f32("B", b_vec),
    ]

    graph = bytearray()
    for n in nodes:
        graph.extend(_field_bytes(1, n))
    graph.extend(_field_str(2, "smc_linear_dst"))
    for init in initializers:
        graph.extend(_field_bytes(5, init))
    graph.extend(_field_bytes(11, _value_info_f32(input_name, ["batch", in_dim])))
    graph.extend(_field_bytes(12, _value_info_f32(output_name, ["batch", 1])))

    return _write_atomic(Path(output_path), _wrap_model(bytes(graph)))


def export_mlp_dst_onnx(
    w1: np.ndarray,
    b1: np.ndarray,
    w2: np.ndarray,
    b2: np.ndarray,
    output_path: str | Path,
    *,
    input_name: str = "features",
    output_name: str = "dst_nt",
) -> Path:
    """Export a 1-hidden-layer ReLU MLP (MatMul -> Add -> Relu -> MatMul -> Add) to ONNX opset-13."""
    w1_arr = np.asarray(w1, dtype="<f4")
    b1_arr = np.asarray(b1, dtype="<f4").reshape(-1)
    w2_arr = np.asarray(w2, dtype="<f4")
    b2_arr = np.asarray(b2, dtype="<f4").reshape(-1)
    in_dim = int(w1_arr.shape[0])

    nodes = [
        _node_proto("MatMul", [input_name, "W1"], ["h1_pre"], name="matmul_1"),
        _node_proto("Add", ["h1_pre", "B1"], ["h1_lin"], name="add_1"),
        _node_proto("Relu", ["h1_lin"], ["h1_act"], name="relu_1"),
        _node_proto("MatMul", ["h1_act", "W2"], ["h2_pre"], name="matmul_2"),
        _node_proto("Add", ["h2_pre", "B2"], [output_name], name="add_2"),
    ]
    initializers = [
        _tensor_proto_f32("W1", w1_arr),
        _tensor_proto_f32("B1", b1_arr),
        _tensor_proto_f32("W2", w2_arr),
        _tensor_proto_f32("B2", b2_arr),
    ]

    graph = bytearray()
    for n in nodes:
        graph.extend(_field_bytes(1, n))
    graph.extend(_field_str(2, "smc_mlp_dst"))
    for init in initializers:
        graph.extend(_field_bytes(5, init))
    graph.extend(_field_bytes(11, _value_info_f32(input_name, ["batch", in_dim])))
    graph.extend(_field_bytes(12, _value_info_f32(output_name, ["batch", 1])))

    return _write_atomic(Path(output_path), _wrap_model(bytes(graph)))
