# 🤖 AI Assistant - Schema Generator

[🇪🇸 Español](AI_ASSISTANT.md) | [🇬🇧 English](AI_ASSISTANT.en.md)

The SynthDataFactory AI Assistant uses **GROQ** with the **openai/gpt-oss-120b** model (configurable with `GROQ_MODEL`) to generate data schemas and suggest sink configuration from natural language descriptions.

> **Note**: the assistant is optional and needs a Groq key (`GROQ_API_KEY`); without a key the button is not shown in the UI. For the general interface see the [README](README.en.md).

![Animation: open the assistant, type "factory IoT sensors with temperature, humidity and status", generate and see the fields loaded](docs/assets/en/ai-assistant.gif)

| | |
|---|---|
| ![AI assistant modal](docs/assets/en/13-ai-assistant.png) | ![Generated schema loaded in the builder](docs/assets/en/14-ai-result.png) |

## 🚀 Setup

### 1. Get a GROQ API Key

1. Go to [https://console.groq.com/keys](https://console.groq.com/keys)
2. Create an account or sign in
3. Generate a new API key
4. Copy the generated key

### 2. Configure the Environment Variable

#### Option A: `.env` file (recommended)

1. Copy `.env.example` to `.env` in the project root:
   ```bash
   cp .env.example .env
   ```

2. Edit `.env`: the `# GROQ_API_KEY=` line ships commented out. Remove the `#` and paste your real key:
   ```
   GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxxxxxxxxxxxxxx
   ```
   (If it is empty or commented out the assistant button does not appear. `.env` is git-ignored; never commit it.)

#### Option B: Shell environment variable

Docker Compose reads `GROQ_API_KEY` from the environment you run `docker compose` in (an already exported variable takes precedence over `.env`).

On Windows (PowerShell):
```powershell
$env:GROQ_API_KEY = "gsk_xxxxxxxxxxxxxxxxxxxxxxxxxxxx"
```

On Linux/Mac:
```bash
export GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

### 3. Recreate Docker Compose

If the system is already running, recreate the containers so they pick up the new variable (a plain `docker compose restart` does **not** re-read `.env`):

```bash
docker compose up -d
```

Check that the key was detected: after reloading the web page the **AI Assistant** button must appear in the top bar (without a key it is not shown).

## 📝 How To Use the AI Assistant

### 1. Open the Assistant

1. Open SynthDataFactory in your browser (http://localhost)
2. Log in (login/register): the endpoint requires authentication and has a per-user rate limit (`SDF_AI_RATE_LIMIT`, 10 per minute by default)
3. Click the **AI Assistant** button in the top bar (only visible when `GROQ_API_KEY` is set)
4. A modal with a text field opens

### 2. Describe Your Data

Describe in natural language the kind of data you want to simulate. Be specific about:
- **Device/system type**: e.g. IoT sensors, users, transactions
- **Important fields**: e.g. temperature, humidity, name, email
- **Value ranges**: e.g. temperature between 20-80 °C
- **Context**: e.g. industrial plant, banking system, social network

### 3. Example Descriptions

#### Example 1: IoT Sensors
```
IoT sensors for temperature, humidity and atmospheric pressure in an industrial plant.
Temperature must be between 20-80°C, humidity between 0-100% and pressure between
900-1100 hPa. Also include the sensor status (OK, WARNING, ERROR).
```

**Expected result**:
- Field `temperatura` (float, min: 20, max: 80)
- Field `humedad` (float, min: 0, max: 100)
- Field `presion` (float, min: 900, max: 1100)
- Field `estado` (choice, options: ["OK", "WARNING", "ERROR"])

#### Example 2: User System
```
User registration system with full name, email, city and country.
Also include a registration date.
```

**Expected result**:
- Field `nombre_completo` (name)
- Field `email` (email)
- Field `ciudad` (city)
- Field `pais` (country)
- Field `fecha_registro` (datetime)

#### Example 3: Bank Transactions
```
Bank transactions with an amount between 10-5000 euros, transaction type
(payment, transfer, withdrawal), and a unique UUID identifier.
```

**Expected result**:
- Field `monto` (float, min: 10, max: 5000)
- Field `tipo_transaccion` (choice, options: ["pago", "transferencia", "retiro"])
- Field `id_transaccion` (uuid)

### 4. Generate the Schema

1. Type your description in the text field
2. Click **Generate Schema** (the description accepts up to 2000 characters)
3. Wait a few seconds while the AI processes your request
4. The schema loads automatically into the designer
5. If the model suggests it, `target_type` and the sink parameters are applied too
6. Review and adjust if needed, then launch the simulation!

## 🗄️ AI Sink Suggestions

The assistant response may include:
- `suggested_target_type`: `file`, `mqtt`, `kafka`, `http`, `rabbitmq`, `postgres`, `mongodb`, `mysql`
- `suggested_sink_config`: recommended settings for that target

If there is not enough technical context, the AI tends to suggest `file` + `json`.

Expected response shape (summary):

```json
{
  "simulation_name": "name",
  "suggested_records": 1000,
  "suggested_target_type": "postgres",
  "suggested_sink_config": {
    "postgres_host": "localhost",
    "postgres_port": 5432,
    "postgres_db": "synthdata",
    "postgres_user": "postgres",
    "postgres_table": "synthetic_data"
  },
  "schema_fields": []
}
```

## 🎯 Supported Field Types

The AI assistant can generate the following field types (depending on model availability and prompt):

| Type | Description | Parameters |
|------|-------------|------------|
| `int` | Integer | min (0), max (100) |
| `float` | Decimal (2 decimals) | min (0), max (100) |
| `name` | Person name (Faker) | - |
| `email` | Email address (Faker) | - |
| `city` | City name (Faker) | - |
| `country` | Country name (Faker) | - |
| `phone` | Phone number | - |
| `address` | Full address | - |
| `company` | Company name | - |
| `job` | Job title | - |
| `ip_address` | IPv4 | - |
| `latitude` | Latitude | - |
| `longitude` | Longitude | - |
| `credit_card` | Credit card (fake) | - |
| `iban` | IBAN code (fake) | - |
| `url` | Web URL | - |
| `choice` | List of options | options, weights (optional) |
| `datetime` | ISO 8601 date and time | - |
| `uuid` | UUID4 unique identifier | - |
| `timeseries` | Synthetic time series | base_value, trend_slope, seasonal_amplitude, seasonal_period, noise_level |

## 🔧 Post-Generation Customization

After the AI generates the schema you can:

1. **Add more fields** manually
2. **Modify value ranges** (min/max)
3. **Adjust null percentages** for each field
4. **Change data types**
5. **Add/remove options** in `choice` fields
6. **Save it as a template** to reuse it

## ⚠️ Troubleshooting

### The "AI Assistant" button does not appear
- This is expected if `GROQ_API_KEY` is empty or commented out in `.env`.
- After editing `.env` run `docker compose up -d` (`restart` is not enough) and reload the page.

### Error: "GROQ_API_KEY not configured in environment variables"
- Check that the `.env` file exists in the project root and that the `GROQ_API_KEY=...` line is not commented out
- Recreate the containers: `docker compose up -d`

### Error: "Error calling AI service"
- Check that your API key is valid
- Check the internet connection from the container
- Check whether you hit the Groq request limit (free tier); the detail is in `docker compose logs backend-api`

### Error: "Error parsing AI response"
- The model returned something that is not valid JSON. Click *Generate Schema* again or rephrase the description.

### Error: "Too many attempts, try again later" (HTTP 429)
- You exceeded `SDF_AI_RATE_LIMIT` (10 requests per minute per user). Wait a minute or raise it in `.env`.

### Error: "GROQ library not installed"
- The backend image is out of date: `docker compose build --no-cache backend-api backend-worker && docker compose up -d`

### The generated schema is not exactly what I need
- The AI assistant does its best but may need manual adjustments
- Be more specific in your description
- Try different phrasings
- Adjust the schema manually after generation

## 📊 Limits and Considerations

- **Model used**: `openai/gpt-oss-120b` by default; configurable with the `GROQ_MODEL` variable
- **Temperature**: 0.7 (balance between creativity and precision)
- **Max tokens**: 2048
- **Response time**: 2-5 seconds typically

## 💡 Tips

1. **Be specific**: the more detailed your description, the better the result
2. **Include ranges**: specify value ranges for numeric fields
3. **Mention units**: e.g. "temperature in °C", "distance in meters"
4. **State the options**: for categorical fields, list the possible values
5. **Always review**: the AI is a helper tool, always check the result

## 🚀 Full Example

**Description**:
```
Weather station data measuring outdoor temperature between -10 and 45 degrees
Celsius, wind speed between 0 and 120 km/h, wind direction (North, South,
East, West), precipitation between 0 and 50 mm, and air quality (Good, Moderate, Bad).
Also include the station ID as a UUID.
```

**Generated Schema**:
```json
{
  "simulation_name": "Weather_Stations",
  "suggested_records": 500,
  "schema_fields": [
    {"name": "temperatura", "type": "float", "min": -10, "max": 45, "null_percentage": 0},
    {"name": "velocidad_viento", "type": "float", "min": 0, "max": 120, "null_percentage": 0},
    {"name": "direccion_viento", "type": "choice", "options": ["North", "South", "East", "West"], "null_percentage": 0},
    {"name": "precipitacion", "type": "float", "min": 0, "max": 50, "null_percentage": 0},
    {"name": "calidad_aire", "type": "choice", "options": ["Good", "Moderate", "Bad"], "null_percentage": 0},
    {"name": "id_estacion", "type": "uuid", "null_percentage": 0}
  ]
}
```

---

**Need help?** Open an issue on [GitHub](https://github.com/JesusRosaB/SynthDataFactory/issues)
