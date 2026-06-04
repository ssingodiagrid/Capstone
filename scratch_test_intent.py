from llm.gemini import llm
from pydantic import BaseModel, Field

class IntentOutput(BaseModel):
    intent: str = Field(description="The intent of the user. Must be exactly 'BUILD' or 'OPTIMIZE'.")
    target: str = Field(description="The target object mentioned, if any. Example: 'Station_3', 'Buffer_2'.")

prompt = "Optimize throughput of Station_3"
structured_llm = llm.with_structured_output(IntentOutput)
result = structured_llm.invoke(prompt)

print(result.dict())
