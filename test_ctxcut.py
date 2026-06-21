"""Quick smoke test for ctxcut — sends a real message and shows token savings."""
from openai import OpenAI

client = OpenAI(base_url="http://localhost:4000/v1", api_key="test")

# Simulate a coding agent: the same system prompt resent verbatim every turn
big_system = "You are a helpful coding assistant.\n" + """
def calculate_total(items):
    total = 0
    for item in items:
        total += item['price'] * item['quantity']
    return total

def apply_discount(total, discount_pct):
    return total * (1 - discount_pct / 100)
""" * 20  # >400 chars to trigger dedup

# Agents resend the IDENTICAL system message every single turn — this is what dedup catches
messages = [
    {"role": "system", "content": big_system},
    {"role": "user",   "content": "What does calculate_total do?"},
    {"role": "assistant", "content": "It sums price * quantity for each item."},
    {"role": "system", "content": big_system},   # resent verbatim — dedup fires here
    {"role": "user",   "content": "What does apply_discount do?"},
    {"role": "assistant", "content": "It applies a percentage discount."},
    {"role": "system", "content": big_system},   # resent again
    {"role": "user",   "content": "Which function should I call first?"},
]

print("Sending request through ctxcut...\n")
response = client.chat.completions.create(
    model="auto",
    messages=messages,
    max_tokens=100,
)

print("Response:", response.choices[0].message.content)
print()

# Pull savings from ctxcut stats
import urllib.request, json
stats = json.loads(urllib.request.urlopen("http://localhost:4000/stats").read())
print("--- ctxcut stats ---")
print(f"  Requests:        {stats['requests']}")
print(f"  Original tokens: {stats['input_tokens_original']}")
print(f"  Optimized tokens:{stats['input_tokens_optimized']}")
print(f"  Tokens saved:    {stats['input_tokens_saved']}")
print(f"  Reduction:       {stats['input_reduction_pct']:.1f}%")
print(f"  Models used:     {stats['model_distribution']}")
