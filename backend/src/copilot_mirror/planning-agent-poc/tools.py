from langchain_core.tools import tool

@tool
def multiply(a: float, b: float) -> float:
    """
        multiply two numbers
    """
    return a * b

@tool
def add(a: float, b: float) -> float:
    """
    add two numbers.
    """

    return a + b

@tool
def divide(a: float, b: float) -> float:
    """
    divide a by b.
    """

    if b == 0:
        raise ValueError('cannot divide by zero')
    return a / b

tools = [multiply, add, divide]