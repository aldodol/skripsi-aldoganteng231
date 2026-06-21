#!/bin/sh
python -c "import db; db.init_db()"
AMQP_URI=${AMQP_URI:-amqp://admin:admin@rabbitmq:5672/saga_app} exec nameko run service --config nameko.yml