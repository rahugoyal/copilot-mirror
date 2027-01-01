from dotenv import load_dotenv

load_dotenv(override=True)

from graph import graph

initial_state = {
    "goal": "Multiply 25 by 4, add 50, then divide by 3",
    "plan": [],
    "current_step": 0,
    "completed_steps": [],
    "last_result": "",
    "final_answer": "",
    "status": "running"

}

result = graph.invoke(initial_state)

print("\n Completed Steps:")
for step in result["completed_steps"]:
    print(step)

print("\n Final Result:")
print(result["final_answer"])


