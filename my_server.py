import openstack
from flask import Flask, jsonify

conn = openstack.connect(cloud='xerces')

# Names of your container and object
CONTAINER  = 'agroup04-peopleCounterStorage'
OBJECT_NAME = 'counter.txt'

app = Flask(__name__)

@app.route('/')
def handle_get():

    # Read current number of visitors from your Swift container
    response = conn.object_store.download_object(OBJECT_NAME, CONTAINER)
    data = bytes(response)
    try:
        n = int(data.decode())
    except Exception:
        n = 0

    # Increment by 1
    n += 1

    # Write your new number of visitors to your Swift container
    conn.object_store.upload_object(
        container=CONTAINER,
        name=OBJECT_NAME,
        data=str(n).encode(),
        content_type='text/plain'
    )
    
    return jsonify(value=n)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
