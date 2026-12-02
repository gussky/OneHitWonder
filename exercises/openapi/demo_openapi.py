message = {"message": "init value"}
def demo_get():
    return message

def demo_put(body):
    message["message"] = body.get("message", message["message"])
    return {"status": "updated"}

def demo_delete():
    message["message"] = ""
    return {"status": "deleted"}