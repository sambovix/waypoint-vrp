# Contributing to RouteOptim

Thank you for your interest in contributing to **RouteOptim**!

## Local Setup

1. **Clone the repository**:
   ```bash
   git clone https://github.com/sambovix/waypoint-vrp.git
   cd waypoint-vrp
   ```

2. **Create and activate a virtual environment**:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements-dev.txt
   ```

4. **Run the application**:
   ```bash
   streamlit run frontend/app.py
   ```

## Pull Request Guidelines

- Ensure your code follows PEP 8 standards with type hints on all function signatures.
- Keep comments concise and focused on explaining non-obvious design choices.
- Run automated tests (`pytest -v`) to ensure all test cases pass without regressions.
- Test your changes locally with both custom CSV files and the sample dataset.
- Submit clear, concise pull requests following Conventional Commits (`feat:`, `fix:`, `docs:`).
