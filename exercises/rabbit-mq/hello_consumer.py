import pika

def on_msg(ch, method, properties, body):
    print("Received:", body.decode())
    ch.basic_ack(method.delivery_tag)

params = pika.ConnectionParameters(host="localhost", port=5672)
conn = pika.BlockingConnection(params)
ch = conn.channel()
ch.queue_declare(queue="hello", durable=True)
# fair dispatch not needed for single consumer; shown later

ch.basic_consume(queue="hello", on_message_callback=on_msg, auto_ack=False)
print("Waiting... Ctrl+C to exit")
ch.start_consuming()