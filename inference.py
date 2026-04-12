import os
import json
import argparse
from openai import OpenAI
from server.environment import IncidentEnvironment, AVAILABLE_COMMANDS

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:11434/v1") # Defaulting to local optionally
MODEL_NAME = os.getenv("MODEL_NAME", "llama3")
HF_TOKEN = os.getenv("HF_TOKEN", "dummy")
LOCAL_IMAGE_NAME = os.getenv("LOCAL_IMAGE_NAME", "meta-pytorch-scaler-env")

def run_task(task_id: str):
    print(f"[START] task={task_id}", flush=True)
    
    env = IncidentEnvironment()
    obs = env.reset(task_id=task_id)
    
    client = OpenAI(base_url=API_BASE_URL, api_key=HF_TOKEN)
    
    tools_list = "\n".join(AVAILABLE_COMMANDS)
    system_prompt = f"""You are an elite Site Reliability Engineer debugging a critical production incident.
You will be provided with an initial alert and environment description.

To investigate, you MUST execute EXACTLY ONE command per turn by printing it as plain text.
Available commands:
{tools_list}

Example command formats:
search_logs("api-gateway", "error")
get_metrics("payment-service", "latency_p99")
check_config("node-1")
diagnose()

Do not wrap commands in markdown blocks or quotes. Just output the literal command.
When you have collected enough evidence, call diagnose()."""
    
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"BEGIN INVESTIGATION\n\nTask: {obs.task_description}\n\nInitial observation:\n{obs.result}"}
    ]
    
    score = 0.0
    
    for step in range(50):
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=messages,
                temperature=0.0,
            )
            llm_text = response.choices[0].message.content.strip()
            
            # Very aggressive command extraction
            lines = [line.strip() for line in llm_text.splitlines() if line.strip() and not line.startswith("`")]
            cmd = lines[-1] if lines else ""
            if not cmd:
                cmd = 'list_services()'

            print(f"[STEP] cmd={cmd}", flush=True)
            
            # Step the environment
            from models import IncidentAction
            obs = env.step(IncidentAction(command=cmd))
            
            # Terminal condition
            if obs.done:
                score = obs.reward # For incident environment, terminal obs reward is the score
                break
                
            messages.append({"role": "assistant", "content": llm_text})
            messages.append({"role": "user", "content": f"Observation:\n{obs.result}"})
            
        except Exception as e:
            print(f"[STEP] cmd=error msg={str(e)}", flush=True)
            break
            
    # Ensure strict float formatting as required by the regex
    print(f"[END] task={task_id} score={score:.4f}", flush=True)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", type=str, help="Specific task ID to run")
    args = parser.parse_args()
    
    tasks = [args.task] if args.task else ["easy_db_timeout", "medium_config_drift", "hard_phantom_deploy"]
    for t in tasks:
        run_task(t)
