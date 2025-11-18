import os
import json
import subprocess
import pathlib
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

DOCKER_SHARED = r"C:\ai_project"
os.makedirs(DOCKER_SHARED, exist_ok=True)

def execute_in_docker(script_text):
    script_path = os.path.join(DOCKER_SHARED, "run.sh")

    with open(script_path, "w", encoding="utf8", newline='\n') as f:
        f.write("#!/bin/bash\nset -e\n" + script_text + "\n")

    os.chmod(script_path, 0o777)

    cmd = [
        "docker", "run", "--rm",
        "-v", "C:\\ai_project:/workspace",
        "ai_vm",
        "bash", "/workspace/run.sh"
    ]

    process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    for line in process.stdout:
        print(line, end="")

    process.wait()
    return ""

genai.configure(api_key=os.getenv("GOOGLE_GENERATIVE_API_KEY"))
MODEL = "gemini-2.5-flash"

conversation_history = []

ALLOWED_ACTIONS = {
    "write_file",
    "read_file",
    "append_file",
    "delete_file",
    "list_dir",
    "docker_exec",
    "help"
}

SEMANTIC_INTERPRET_PROMPT = """
You are an NLP interpreter for a natural-language programming assistant.
Your job:
1. Interpret the user's intent.
2. Output JSON ONLY:
{
  "intent": "...",
  "target": "...",
  "data": "...",
  "reasoning": "..."
}
"""

COMMAND_CONVERSION_PROMPT = """
Convert semantic intent into final command JSON.
Allowed actions: write_file, read_file, append_file, delete_file, list_dir, docker_exec, help
Schema:
{
  "action": "...",
  "path": "relative file path",
  "content": "...",
  "script": "bash script for docker_exec"
}
Any instruction involving python execution, pip install, venv creation, running code, installing packages, or executing linux commands must be converted into:
{
  "action": "docker_exec",
  "script": "<bash commands>"
}
Output ONLY JSON.
"""

def host_path(rel):
    return os.path.join(DOCKER_SHARED, rel.replace("/", "\\"))

def execute(intent):
    action = intent.get("action")
    conversation_history.append({"intent": intent})

    if action == "docker_exec":
        return execute_in_docker(intent["script"])

    if action == "write_file":
        path = host_path(intent["path"])
        with open(path, "w", encoding="utf8") as f:
            f.write(intent.get("content", ""))
        return "File written."

    if action == "append_file":
        path = host_path(intent["path"])
        with open(path, "a", encoding="utf8") as f:
            f.write(intent.get("content", "") + "\n")
        return "Appended."

    if action == "read_file":
        path = host_path(intent["path"])
        if not os.path.exists(path):
            return "File not found."
        return open(path, "r", encoding="utf8").read()

    if action == "delete_file":
        path = host_path(intent["path"])
        if os.path.exists(path):
            os.remove(path)
            return "Deleted."
        return "File not found."

    if action == "list_dir":
        files = os.listdir(DOCKER_SHARED)
        return "\n".join(files)

    if action == "help":
        return str(ALLOWED_ACTIONS)

    return "Unknown action."

def nlp_interpret(user_text):
    payload = SEMANTIC_INTERPRET_PROMPT + "\nConversation:\n" + json.dumps(conversation_history[-10:], indent=2) + "\nUser: " + user_text
    r = genai.GenerativeModel(MODEL).generate_content(payload)
    txt = r.text.strip()
    return json.loads(txt[txt.find("{"):txt.rfind("}")+1])

def nlp_to_command(semantic_json):
    payload = COMMAND_CONVERSION_PROMPT + "\nSemantic:\n" + json.dumps(semantic_json, indent=2)
    r = genai.GenerativeModel(MODEL).generate_content(payload)
    txt = r.text.strip()
    return json.loads(txt[txt.find("{"):txt.rfind("}")+1])

def repl():
    print("Dockerized AI Terminal Ready.\n")

    while True:
        nl = input("nl> ").strip()

        if nl.lower() == "thank you":
            print("Exiting. Goodbye.")
            break

        if nl.lower() in ("exit", "quit"):
            break

        try:
            semantic = nlp_interpret(nl)
            print("[Semantic]", semantic)

            intent = nlp_to_command(semantic)
            print("[Final Intent]", intent)

            output = execute(intent)
            if output.strip():
                print(output, "\n")

        except Exception as e:
            print("ERROR:", e, "\n")

repl()
