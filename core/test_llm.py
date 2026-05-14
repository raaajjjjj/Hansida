import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.llm import get_response

response = get_response(
    prompt="Say hello",
    user_id="test_user"
)
print(response)
