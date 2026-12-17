import pytest

from aria.media_generation import (
    ComfyUIMediaGenerator,
    validate_comfy_endpoint,
)


def test_comfy_endpoint_is_loopback_only():
    assert validate_comfy_endpoint("http://127.0.0.1") == "http://127.0.0.1:8188"
    assert validate_comfy_endpoint("http://localhost:8189") == "http://localhost:8189"
    for endpoint in (
        "https://127.0.0.1:8188",
        "http://example.com:8188",
        "http://192.168.1.10:8188",
        "http://user:pass@127.0.0.1:8188",
        "http://127.0.0.1:8188/path",
    ):
        with pytest.raises(ValueError):
            validate_comfy_endpoint(endpoint)


def test_workflow_prompt_input_is_updated_on_copy():
    workflow = {"4": {"inputs": {"text": "old"}, "class_type": "CLIPTextEncode"}}
    import json
    prepared = json.loads(json.dumps(workflow))
    ComfyUIMediaGenerator._set_node_input(prepared, "4", "text", "new prompt")
    assert prepared["4"]["inputs"]["text"] == "new prompt"
    assert workflow["4"]["inputs"]["text"] == "old"


def test_workflow_input_must_exist():
    workflow = {"4": {"inputs": {"text": "old"}}}
    with pytest.raises(ValueError, match="does not exist"):
        ComfyUIMediaGenerator._set_node_input(workflow, "4", "missing", "x")


def test_history_output_parser_accepts_image_and_video_files():
    entry = {
        "outputs": {
            "10": {
                "images": [{"filename": "still.png", "subfolder": "", "type": "output"}],
                "gifs": [{"filename": "clip.mp4", "subfolder": "renders", "type": "output"}],
            }
        }
    }
    refs = ComfyUIMediaGenerator._output_references(entry)
    assert [item["filename"] for item in refs] == ["still.png", "clip.mp4"]


def test_history_output_parser_rejects_path_traversal_and_unknown_files():
    entry = {
        "outputs": {
            "10": {
                "images": [
                    {"filename": "../outside.png", "subfolder": "", "type": "output"},
                    {"filename": "unsafe.exe", "subfolder": "", "type": "output"},
                    {"filename": "good.png", "subfolder": "../escape", "type": "output"},
                    {"filename": "input.png", "subfolder": "", "type": "input"},
                ]
            }
        }
    }
    assert ComfyUIMediaGenerator._output_references(entry) == []


def test_generator_rejects_unknown_media_kind():
    generator = ComfyUIMediaGenerator()
    with pytest.raises(ValueError, match="media_kind"):
        generator.generate({}, output_dir="out", media_kind="audio")


def test_generator_requires_prompt_node_when_prompt_is_supplied():
    generator = ComfyUIMediaGenerator()
    workflow = {"4": {"inputs": {"text": "old"}}}
    with pytest.raises(ValueError, match="prompt_node_id"):
        generator.generate(workflow, output_dir="out", prompt="A landscape")


def test_invalid_output_timeout_is_rejected():
    with pytest.raises(ValueError):
        ComfyUIMediaGenerator(timeout_seconds=0)
