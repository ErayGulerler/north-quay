"""Nova Lite chat completions mapped to the desk's read-only tool loop."""
import json
import os
from http.client import HTTPSConnection

from store import Problem


MODEL = "amazon/nova-lite-v1"


def finding_tool(building):
    fields = {
        "building": {"type": "string", "enum": [building]},
        "claim": {"type": "string", "description": "Copy verified_claim exactly from compare_schedule."},
        "evidence_ids": {"type": "array", "items": {"type": "string"},
                         "description": "Include current.ref from compare_schedule and the exact id of each clause where applies is true from find_wording."},
        "missing_condition": {"type": "string", "description": "Copy missing_condition exactly from compare_schedule."},
        "next_action": {"type": "string", "enum": ["Refer to underwriter", "Retain provisional approval"]},
    }
    schema = {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}
    return {"toolSpec": {"name": "submit_finding", "description": "Propose the sourced finding for human review.",
                         "inputSchema": {"json": schema}}}


def chat_history(system, messages):
    history = [{"role": "system", "content": block["text"]} for block in system]
    for message in messages:
        text = []
        calls = []
        for block in message["content"]:
            if "text" in block:
                text.append(block["text"])
            elif "toolUse" in block:
                tool = block["toolUse"]
                calls.append({"type": "function", "id": tool["toolUseId"], "function": {
                    "name": tool["name"], "arguments": json.dumps(tool["input"])}})
            else:
                reply = block["toolResult"]
                history.append({"role": "tool", "tool_call_id": reply["toolUseId"],
                                "content": json.dumps(reply["content"][0]["json"])})
        if text or calls:
            entry = {"role": message["role"], "content": "".join(text) or None}
            if calls:
                entry["tool_calls"] = calls
            history.append(entry)
    return history


class OpenRouterNova:
    def converse(self, *, modelId, system, messages, toolConfig, inferenceConfig):
        key = os.getenv("OPENROUTER_API_KEY")
        if not key:
            raise Problem(503, "Configure OPENROUTER_API_KEY for the review worker.")
        tools = []
        for item in toolConfig["tools"]:
            spec = item["toolSpec"]
            tools.append({"type": "function", "function": {"name": spec["name"],
                          "description": spec["description"], "parameters": spec["inputSchema"]["json"]}})
        payload = {"model": MODEL, "messages": chat_history(system, messages), "tools": tools,
                   "provider": {"require_parameters": True}, "temperature": inferenceConfig["temperature"],
                   "max_tokens": inferenceConfig["maxTokens"]}
        if "toolChoice" in toolConfig:
            payload["tools"] = [tool for tool in tools if tool["function"]["name"] == "submit_finding"]
            payload["messages"][0]["content"] += " All required reads are complete. Now call submit_finding once with the sourced finding. Include the current schedule ref and the applicable endorsement ID."
        connection = HTTPSConnection("openrouter.ai", timeout=12)
        try:
            connection.request("POST", "/api/v1/chat/completions", json.dumps(payload).encode(),
                               {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
            response = connection.getresponse()
            if response.status != 200:
                raise Problem(503, f"OpenRouter returned HTTP {response.status}. Check key, credits and model availability.")
            data = json.load(response)
        finally:
            connection.close()
        if data.get("model") != MODEL:
            raise Problem(502, "The response did not identify the requested Nova Lite model.")
        choice = data["choices"][0]
        reason = choice["finish_reason"]
        if reason not in ("stop", "tool_calls"):
            raise Problem(502, "Nova Lite returned an incomplete review turn.")
        message = choice["message"]
        blocks = [{"text": message["content"]}] if message.get("content") else []
        for tool in message.get("tool_calls") or []:
            fn = tool["function"]
            blocks.append({"toolUse": {"toolUseId": tool["id"], "name": fn["name"],
                                      "input": json.loads(fn["arguments"])}})
        usage = data["usage"]
        return {"output": {"message": {"role": "assistant", "content": blocks}},
                "stopReason": "tool_use" if reason == "tool_calls" else "end_turn",
                "usage": {"inputTokens": usage["prompt_tokens"], "outputTokens": usage["completion_tokens"],
                          "totalTokens": usage["total_tokens"]}}
