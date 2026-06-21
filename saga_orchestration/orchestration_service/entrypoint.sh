#!/bin/sh
AMQP_URI=${AMQP_URI:-amqp://admin:admin@rabbitmq:5672/saga_app} exec nameko run service --config nameko.yml