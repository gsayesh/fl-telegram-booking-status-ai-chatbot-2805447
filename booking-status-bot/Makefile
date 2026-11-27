REF ?= BK-48213

up:        ## build and start the bot (and the demo API while COMPOSE_PROFILES=demo)
	docker compose up -d --build
logs:      ## follow the bot's log
	docker compose logs -f bot
selftest:  ## check the booking-API connection and field mapping without Telegram
	docker compose run --rm bot python -m bot selftest $(REF)
test:      ## unit + conversation tests
	python -m pytest -q
e2e:       ## offline end-to-end run: real bot container + Bot API emulator + mock booking API
	docker compose -f docker-compose.yml -f e2e/compose.e2e.yml up --build --abort-on-container-exit --exit-code-from e2e
