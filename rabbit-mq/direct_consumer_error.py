import pika

conn = pika.BlockingConnection(pika.ConnectionParameters("localhost"))
ch = conn.channel()
ch.exchange_declare(exchange="direct_logs", exchange_type="direct", durable=True)

q = ch.queue_declare(queue="errors", durable=True)
ch.queue_bind(exchange="direct_logs", queue="errors", routing_key="error")

def on_msg(ch_, method, props, body):
    print("ERROR queue got:", body.decode())
    ch_.basic_ack(method.delivery_tag)

ch.basic_consume(queue="errors", on_message_callback=on_msg, auto_ack=False)
print("Waiting for errors...")
ch.start_consuming()