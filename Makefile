up:
	docker compose up --build -d
down:
	docker compose down
test:
	pytest -q --cov=routes
lint:
	ruff check
	ruff format --check
benchmark:
	python manage.py benchmark_routes
