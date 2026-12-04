### Curls for testing

# submit an answer: 202, copy the submission_id
curl -i -X POST http://129.192.69.2:30081/submissions -H 'Content-Type: application/json' \
  -d '{"player":"melker","question":3,"answer":"Bohemian Rhapsody"}'

# check on it: 200
curl -i http://129.192.69.2:30081/submissions/<submission_id>

# leaderboard: 200, empty for now
curl -i http://129.192.69.2:30081/leaderboard

Should fail

# no answer: 400
curl -i -X POST http://129.192.69.2:30081/submissions -H 'Content-Type: application/json' \
  -d '{"player":"melker","question":3}'

# question isn't 1-5: 400
curl -i -X POST http://129.192.69.2:30081/submissions -H 'Content-Type: application/json' \
  -d '{"player":"melker","question":9,"answer":"Bohemian Rhapsody"}'

# submission doesn't exist: 404
curl -i http://129.192.69.2:30081/submissions/nope

Questions give a 404 untill there's some in Redis, so add five fake ones first:

for i in 1 2 3 4 5; do
  kubectl -n wonder exec deploy/redis -- redis-cli hset "question:$(date -u +%F):$i" \
    question "Test question $i" question_category release_year
done

curl -i http://129.192.69.2:30081/question

What the status tells you:
- queued: the worker hasn't picked it up
- processing: the worker picked it up, but crashed or ain't finished
- scored: the whole loop works 🔥