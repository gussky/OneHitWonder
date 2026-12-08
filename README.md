# Deploy to cloud
    kubectl -n wonder rollout restart deployment/app deployment/worker deployment/nginx
    kubectl -n wonder rollout status deployment/worker
    kubectl -n wonder get pods

## clear redis cache:
    kubectl -n wonder exec deploy/redis -- sh -c "redis-cli --scan --pattern 'song:*' | xargs -r redis-cli del"
## get logs from pods:
    kubectl -n wonder get pods
    kubectl -n wonder logs deploy/worker
## check whats in redis:
    R="kubectl -n wonder exec deploy/redis -- redis-cli"
    $R hgetall <key>
## copy test questions to todays date:
    for i in 1 2 3 4 5; do
        $R COPY question:2026-12-07:$i question:2026-12-08:$i
    done

# Run locally
### RUn locally (frontend: localhost:8080, API directly: localhost:5000, RabbitMQ: localhost:15672):
    docker compose up --build -d #start
    docker compose logs -f worker #watch worker process jobs
    docker compose up --build -d app worker #rebuild after changing code
    docker compose down #stop (add -v to clear data)

### look inside redis:
    docker compose exec redis redis-cli keys '*'


# Curls for testing

### submit an answer: 202, copy the submission_id
    curl -i -X POST http://129.192.69.2:30081/submissions -H 'Content-Type: application/json' \
      -d '{"player":"melker","question":3,"answer":"Bohemian Rhapsody"}'

### check on it: 200
    curl -i http://129.192.69.2:30081/submissions/<submission_id>

### leaderboard: 200, empty for now
    curl -i http://129.192.69.2:30081/leaderboard

Should fail

### no answer: 400
    curl -i -X POST http://129.192.69.2:30081/submissions -H 'Content-Type: application/json' \
  -d '{"player":"melker","question":3}'

### question isn't 1-5: 400
    curl -i -X POST http://129.192.69.2:30081/submissions -H 'Content-Type: application/json' \
      -d '{"player":"melker","question":9,"answer":"Bohemian Rhapsody"}'

### submission doesn't exist: 404
    curl -i http://129.192.69.2:30081/submissions/nope

Questions give a 404 untill there is some in Redis, so add five fake ones first:

    for i in 1 2 3 4 5; do
      kubectl -n wonder exec deploy/redis -- redis-cli hset "question:$(date -u +%F):$i" \
        question "A song released in 1975" question_category release_year question_value 1975
    done

curl -i http://129.192.69.2:30081/question
