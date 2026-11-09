import openstack

# Connect to the cloud defined in clouds.yaml
conn = openstack.connect(cloud='xerces')

# List servers
for server in conn.compute.servers():
    print(f"Name: {server.name}, ID: {server.id}, Status: {server.status}")
