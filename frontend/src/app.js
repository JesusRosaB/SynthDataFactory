    // --- DICCIONARIO I18N ---
    const i18n = {
        es: {
            title: "SynthDataFactory",
            designer_title: "Diseñador de Generación",
            status: {
                system: "Estado Sistema",
                connected: "API Conectada",
                disconnected: "API Desconectada",
                active_sims: "Simulaciones Activas",
                no_activity: "Sin actividad",
                files: "Archivos Generados",
                refresh: "Refrescar",
                autosaved: "Guardado automático"
            },
            tabs: {
                simulations: "Activas",
                templates: "Plantillas",
                dashboard: "Dashboard",
                files: "Archivos",
                history: "Histórico"
            },
            buttons: {
                clean: "Limpiar",
                launch: "LANZAR AHORA",
                stop: "PARAR",
                pause: "Pausar",
                resume: "Reanudar",
                add_field: "+ Campo",
                download: "Descargar",
                save_template: "Guardar Plantilla",
                duplicate: "Duplicar",
                delete: "Eliminar",
                export: "Exportar",
                import: "Importar",
                preview: "Vista Previa",
                cancel: "Cancelar",
                save: "Guardar",
                close: "Cerrar",
                ai_assistant: "Asistente IA"
            },
            config: {
                header: "1. Configuración Global",
                name: "Nombre Simulación",
                records: "Total Registros",
                delay: "Delay (seg)",
                device_check: "Múltiples Dispositivos",
                device_note: "Se inyectará un campo sensor_id automáticamente."
            },
            sink: {
                header: "2. Destino (Sink)",
                format: "Formato",
                ph_host: "Broker Host (ej: test.mosquitto.org)",
                ph_port: "Puerto",
                ph_topic: "Topic / Tema",
                ph_url: "https://mi-api.com/webhook",
                ph_bootstrap: "Bootstrap Servers",
                ph_queue: "Nombre Cola",
                ph_pg_host: "PostgreSQL Host (ej: localhost)",
                ph_pg_db: "Base de datos PostgreSQL",
                ph_pg_user: "Usuario PostgreSQL",
                ph_pg_password: "Password PostgreSQL",
                ph_pg_table: "Tabla (ej: synthetic_data)",
                ph_mongo_uri: "MongoDB URI (ej: mongodb://localhost:27017)",
                ph_mongo_db: "Base de datos MongoDB",
                ph_mongo_collection: "Colección (ej: synthetic_data)",
                ph_mysql_host: "MySQL Host (ej: localhost)",
                ph_mysql_db: "Base de datos MySQL",
                ph_mysql_user: "Usuario MySQL",
                ph_mysql_password: "Password MySQL",
                ph_mysql_table: "Tabla (ej: synthetic_data)"
            },
            schema: {
                header: "3. Modelo de Datos",
                empty: "Añade campos para empezar",
                col_null: "% Null",
                ph_name: "Nombre Campo",
                ph_min: "Min",
                ph_max: "Max",
                ph_opts: "Op1, Op2, Op3",
                ph_weights: "Pesos: 0.7, 0.2, 0.1 (opcional)",
                ph_base: "Base: 50",
                ph_trend: "Tendencia: 0.5",
                ph_amplitude: "Amplitud: 10",
                ph_period: "Período: 20",
                ph_noise: "Ruido: 2"
            },
            types: {
                int: "Entero",
                float: "Decimal",
                name: "Nombre Persona",
                email: "Email",
                city: "Ciudad",
                country: "País",
                phone: "Teléfono",
                address: "Dirección",
                company: "Empresa",
                job: "Profesión",
                ip_address: "IP Address",
                latitude: "Latitud",
                longitude: "Longitud",
                credit_card: "Tarjeta Crédito",
                iban: "IBAN",
                url: "URL",
                choice: "Lista Opciones",
                datetime: "Fecha/Hora",
                uuid: "UUID",
                timeseries: "Serie Temporal"
            },
            templates: {
                empty: "Sin plantillas guardadas",
                save_title: "Guardar Plantilla",
                name_label: "Nombre de la plantilla",
                name_placeholder: "Ej: Sensores IoT",
                records: "registros",
                fields: "campos"
            },
            history: {
                empty: "No hay simulaciones en el histórico",
                records: "registros",
                fields: "campos"
            },
            dashboard: {
                loading: "Cargando estadísticas...",
                total_sims: "Simulaciones",
                total_records: "Registros Generados",
                avg_duration: "Duración Promedio",
                by_status: "Por Estado",
                by_format: "Por Formato",
                recent_activity: "Actividad Reciente"
            },
            preview: {
                title: "Vista Previa del JSON"
            },
            ai: {
                title: "Asistente IA - Generador de Esquemas",
                info: "Describe qué tipo de datos quieres simular y la IA generará automáticamente el esquema y sugerirá el sink más adecuado.",
                description_label: "Descripción de los datos",
                description_placeholder: "Ej: Sensores IoT de temperatura, humedad y presión atmosférica en una planta industrial",
                generate_btn: "Generar Esquema",
                generating: "Generando...",
                error: "Error al generar esquema",
                success: "¡Esquema generado con éxito!"
            },
            validation: {
                no_fields: "Debes añadir al menos un campo al esquema",
                invalid_config: "Configuración inválida. Revisa los campos.",
                missing_sink: "Faltan datos obligatorios del sink seleccionado."
            },
            auth: {
                access: "Acceder",
                login: "Login",
                register: "Registro",
                logout: "Salir",
                login_title: "Iniciar sesión",
                register_title: "Crear cuenta",
                go_register: "Crear cuenta",
                go_login: "Ya tengo cuenta",
                username: "Usuario",
                password: "Contraseña",
                mandatory: "Para usar SynthDataFactory necesitas iniciar sesión o crear una cuenta.",
                helper: "Puedes iniciar sesión si ya tienes cuenta o crear una nueva en un solo paso.",
                login_required: "Debes iniciar sesión para lanzar simulaciones",
                required: "Usuario y contraseña son obligatorios",
                success_login: "Sesión iniciada",
                success_register: "Cuenta creada",
                error: "Error de autenticación"
            }
        },
        en: {
            title: "SynthDataFactory",
            designer_title: "Generation Designer",
            status: {
                system: "System Status",
                connected: "API Connected",
                disconnected: "API Disconnected",
                active_sims: "Active Simulations",
                no_activity: "No activity",
                files: "Generated Files",
                refresh: "Refresh List",
                autosaved: "Auto-saved"
            },
            tabs: {
                simulations: "Active",
                templates: "Templates",
                dashboard: "Dashboard",
                files: "Files",
                history: "History"
            },
            buttons: {
                clean: "Reset",
                launch: "LAUNCH NOW",
                stop: "STOP",
                pause: "Pause",
                resume: "Resume",
                add_field: "+ Field",
                download: "Download",
                save_template: "Save Template",
                duplicate: "Duplicate",
                delete: "Delete",
                export: "Export",
                import: "Import",
                preview: "Preview",
                cancel: "Cancel",
                save: "Save",
                close: "Close",
                ai_assistant: "AI Assistant"
            },
            config: {
                header: "1. Global Config",
                name: "Simulation Name",
                records: "Total Records",
                delay: "Delay (sec)",
                device_check: "Multiple Devices",
                device_note: "A sensor_id field will be injected automatically."
            },
            sink: {
                header: "2. Target (Sink)",
                format: "Format",
                ph_host: "Broker Host (e.g., test.mosquitto.org)",
                ph_port: "Port",
                ph_topic: "Topic",
                ph_url: "https://my-api.com/webhook",
                ph_bootstrap: "Bootstrap Servers",
                ph_queue: "Queue Name",
                ph_pg_host: "PostgreSQL Host (e.g., localhost)",
                ph_pg_db: "PostgreSQL Database",
                ph_pg_user: "PostgreSQL User",
                ph_pg_password: "PostgreSQL Password",
                ph_pg_table: "Table (e.g., synthetic_data)",
                ph_mongo_uri: "MongoDB URI (e.g., mongodb://localhost:27017)",
                ph_mongo_db: "MongoDB Database",
                ph_mongo_collection: "Collection (e.g., synthetic_data)",
                ph_mysql_host: "MySQL Host (e.g., localhost)",
                ph_mysql_db: "MySQL Database",
                ph_mysql_user: "MySQL User",
                ph_mysql_password: "MySQL Password",
                ph_mysql_table: "Table (e.g., synthetic_data)"
            },
            schema: {
                header: "3. Data Model",
                empty: "Add fields to start",
                col_null: "% Null",
                ph_name: "Field Name",
                ph_min: "Min",
                ph_max: "Max",
                ph_opts: "Op1, Op2, Op3",
                ph_weights: "Weights: 0.7, 0.2, 0.1 (optional)",
                ph_base: "Base: 50",
                ph_trend: "Trend: 0.5",
                ph_amplitude: "Amplitude: 10",
                ph_period: "Period: 20",
                ph_noise: "Noise: 2"
            },
            types: {
                int: "Integer",
                float: "Float",
                name: "Person Name",
                email: "Email",
                city: "City",
                country: "Country",
                phone: "Phone Number",
                address: "Address",
                company: "Company",
                job: "Job Title",
                ip_address: "IP Address",
                latitude: "Latitude",
                longitude: "Longitude",
                credit_card: "Credit Card",
                iban: "IBAN",
                url: "URL",
                choice: "Choice List",
                datetime: "Timestamp",
                uuid: "UUID",
                timeseries: "Time Series"
            },
            templates: {
                empty: "No saved templates",
                save_title: "Save Template",
                name_label: "Template name",
                name_placeholder: "e.g., IoT Sensors",
                records: "records",
                fields: "fields"
            },
            history: {
                empty: "No simulations in history",
                records: "records",
                fields: "fields"
            },
            dashboard: {
                loading: "Loading statistics...",
                total_sims: "Simulations",
                total_records: "Generated Records",
                avg_duration: "Average Duration",
                by_status: "By Status",
                by_format: "By Format",
                recent_activity: "Recent Activity"
            },
            preview: {
                title: "JSON Preview"
            },
            ai: {
                title: "AI Assistant - Schema Generator",
                info: "Describe what data you want to simulate and AI will generate the schema and suggest the best sink.",
                description_label: "Data Description",
                description_placeholder: "e.g., IoT sensors for temperature, humidity, and atmospheric pressure in an industrial plant",
                generate_btn: "Generate Schema",
                generating: "Generating...",
                error: "Error generating schema",
                success: "Schema generated successfully!"
            },
            validation: {
                no_fields: "You must add at least one field to the schema",
                invalid_config: "Invalid configuration. Check the fields.",
                missing_sink: "Missing required fields for the selected sink."
            },
            auth: {
                access: "Access",
                login: "Login",
                register: "Register",
                logout: "Logout",
                login_title: "Sign in",
                register_title: "Create account",
                go_register: "Create account",
                go_login: "I already have one",
                username: "Username",
                password: "Password",
                mandatory: "You must sign in or create an account to use SynthDataFactory.",
                helper: "Use login if you already have an account, or register a new one.",
                login_required: "You must be logged in to launch simulations",
                required: "Username and password are required",
                success_login: "Logged in",
                success_register: "Account created",
                error: "Authentication error"
            }
        }
    };

    const { createApp } = Vue;
    createApp({
        data() {
            return {
                lang: 'es',
                serverStatus: false,
                loading: false,
                simulations: {},
                files: [],
                history: [],
                stats: null,
                activeTab: 'sims',
                templates: [],
                showSaveTemplateModal: false,
                showPreview: false,
                showAIAssistant: false,
                showAuthModal: false,
                authMode: 'login',
                authToken: '',
                currentUser: '',
                authForm: { username: '', password: '' },
                newTemplateName: '',
                aiEnabled: false,
                aiDescription: '',
                aiLoading: false,
                showAutosave: false,
                autosaveTimeout: null,
                config: {
                    simulation_name: "Simulacion_IoT",
                    total_records: 100,
                    delay_seconds: 0.1,
                    device_count: 1,
                    target_type: 'file',
                    file_format: 'json',
                    schema_fields: [
                        { name: "temperatura", type: "float", min: 20, max: 80, null_percentage: 0 },
                        { name: "estado", type: "choice", options: ["ON", "OFF", "STANDBY"], null_percentage: 0 }
                    ],
                    mqtt_host: "test.mosquitto.org", mqtt_port: 1883, mqtt_topic: "sensor/data",
                    http_url: "",
                    kafka_bootstrap: "localhost:9092", kafka_topic: "my-topic",
                    rabbitmq_host: "localhost", rabbitmq_queue: "my_queue",
                    postgres_host: "localhost", postgres_port: 5432, postgres_db: "synthdata", postgres_user: "postgres", postgres_password: "", postgres_table: "synthetic_data",
                    mongodb_uri: "mongodb://localhost:27017", mongodb_db: "synthdata", mongodb_collection: "synthetic_data",
                    mysql_host: "localhost", mysql_port: 3306, mysql_db: "synthdata", mysql_user: "root", mysql_password: "", mysql_table: "synthetic_data"
                }
            }
        },
        computed: {
            txt() {
                return i18n[this.lang];
            }
        },
        watch: {
            config: {
                handler() {
                    this.scheduleAutosave();
                },
                deep: true
            }
        },
        async mounted() {
            await this.loadFromStorage();
            await this.initializeAuth();
            await this.loadTemplates();
            this.checkStatus();
            setInterval(this.pollStatus, 2000);
            this.loadFiles();
            setInterval(this.loadFiles, 3000); // Auto-refresh files every 3 seconds
            try {
                const r = await fetch('/api/config/features');
                if (r.ok) {
                    const d = await r.json();
                    this.aiEnabled = d.ai_enabled === true;
                }
            } catch (e) {
                console.error('Could not load features config:', e);
            }
        },
        methods: {
            async apiFetch(url, options = {}) {
                const headers = options.headers ? {...options.headers} : {};
                if (this.authToken) {
                    headers['Authorization'] = `Bearer ${this.authToken}`;
                }
                const response = await fetch(url, {...options, headers});
                if (response.status === 401) {
                    this.currentUser = '';
                    this.authToken = '';
                    await this.storageDelete('auth_token');
                    await this.storageDelete('auth_user');
                }
                return response;
            },

            // API errors: `detail` is a string, or a list of validation errors ({msg}); never show "[object Object]"
            formatApiDetail(d, fallback) {
                const detail = d && d.detail;
                if (typeof detail === 'string' && detail) return detail;
                if (Array.isArray(detail) && detail.length) {
                    return detail.map(x => (x && x.msg) ? x.msg : String(x)).join('; ');
                }
                return fallback;
            },

            async apiError(response, fallback) {
                let d = null;
                try { d = await response.json(); } catch (_) { /* not JSON */ }
                return this.formatApiDetail(d, fallback || `HTTP ${response.status}`);
            },

            async downloadFile(f) {
                try {
                    const r = await this.apiFetch('/api/files/download-token/' + encodeURIComponent(f), {method: 'POST'});
                    if (!r.ok) throw new Error(await this.apiError(r));
                    const d = await r.json();
                    window.location.href = '/api/files/download/' + encodeURIComponent(f) + '?dl=' + encodeURIComponent(d.token);
                } catch (e) {
                    alert(`${this.txt.auth.error}: ${e.message}`);
                }
            },

            openAuth(mode) {
                this.authMode = mode;
                this.authForm = { username: '', password: '' };
                this.showAuthModal = true;
            },

            async initializeAuth() {
                this.authToken = (await this.storageGet('auth_token')) || '';
                this.currentUser = (await this.storageGet('auth_user')) || '';
                if (!this.authToken) {
                    this.openAuth('login');
                    return;
                }
                try {
                    const r = await this.apiFetch('/api/auth/me');
                    if (!r.ok) {
                        this.authToken = '';
                        this.currentUser = '';
                        this.openAuth('login');
                    } else {
                        const d = await r.json();
                        this.currentUser = d.username;
                    }
                } catch (e) {
                    console.error(e);
                    this.openAuth('login');
                }
            },

            async submitAuth() {
                if (!this.authForm.username.trim() || !this.authForm.password.trim()) {
                    alert(this.txt.auth.required);
                    return;
                }
                const endpoint = this.authMode === 'login' ? '/api/auth/login' : '/api/auth/register';
                try {
                    const r = await fetch(endpoint, {
                        method: 'POST',
                        headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify(this.authForm)
                    });
                    const d = await r.json();
                    if (!r.ok) {
                        throw new Error(this.formatApiDetail(d, this.txt.auth.error));
                    }
                    this.authToken = d.token;
                    this.currentUser = d.username;
                    await this.storageSet('auth_token', d.token);
                    await this.storageSet('auth_user', d.username);
                    this.showAuthModal = false;
                    alert(this.authMode === 'login' ? this.txt.auth.success_login : this.txt.auth.success_register);
                    this.pollStatus();
                    this.loadFiles();
                } catch (e) {
                    alert(`${this.txt.auth.error}: ${e.message}`);
                }
            },

            async logout() {
                try {
                    await this.apiFetch('/api/auth/logout', {method: 'POST'});
                } catch (e) {
                    console.error(e);
                }
                this.authToken = '';
                this.currentUser = '';
                this.simulations = {};
                this.files = [];
                this.history = [];
                this.stats = null;
                await this.storageDelete('auth_token');
                await this.storageDelete('auth_user');
                this.openAuth('login');
            },

            toggleLang() {
                this.lang = this.lang === 'es' ? 'en' : 'es';
                this.saveToStorage();
            },
            
            // ===== STORAGE HELPER (Compatible con window.storage y localStorage) =====
            async storageGet(key) {
                if (typeof window.storage !== 'undefined') {
                    try {
                        const result = await window.storage.get(key);
                        return result ? result.value : null;
                    } catch (e) {
                        return null;
                    }
                } else {
                    return localStorage.getItem(key);
                }
            },
            
            async storageSet(key, value) {
                if (typeof window.storage !== 'undefined') {
                    try {
                        await window.storage.set(key, value);
                    } catch (e) {
                        console.error('Storage error:', e);
                    }
                } else {
                    localStorage.setItem(key, value);
                }
            },
            
            async storageDelete(key) {
                if (typeof window.storage !== 'undefined') {
                    try {
                        await window.storage.delete(key);
                    } catch (e) {
                        console.error('Storage error:', e);
                    }
                } else {
                    localStorage.removeItem(key);
                }
            },
            
            async storageList(prefix) {
                if (typeof window.storage !== 'undefined') {
                    try {
                        const result = await window.storage.list(prefix);
                        return result ? result.keys : [];
                    } catch (e) {
                        return [];
                    }
                } else {
                    const keys = [];
                    for (let i = 0; i < localStorage.length; i++) {
                        const key = localStorage.key(i);
                        if (key.startsWith(prefix)) {
                            keys.push(key);
                        }
                    }
                    return keys;
                }
            },
            
            // ===== STORAGE METHODS =====
            async loadFromStorage() {
                try {
                    const savedData = await this.storageGet('current_config');
                    if (savedData) {
                        const saved = JSON.parse(savedData);
                        this.config = saved.config || this.config;
                        this.lang = saved.lang || 'es';
                    }
                } catch (e) {
                    console.log('No previous config found');
                }
            },
            
            async saveToStorage() {
                try {
                    await this.storageSet('current_config', JSON.stringify({
                        config: this.config,
                        lang: this.lang
                    }));
                } catch (e) {
                    console.error('Error saving config:', e);
                }
            },
            
            scheduleAutosave() {
                if (this.autosaveTimeout) {
                    clearTimeout(this.autosaveTimeout);
                }
                this.autosaveTimeout = setTimeout(() => {
                    this.saveToStorage();
                    this.showAutosaveIndicator();
                }, 1000);
            },
            
            showAutosaveIndicator() {
                this.showAutosave = true;
                setTimeout(() => {
                    this.showAutosave = false;
                }, 2000);
            },
            
            // ===== TEMPLATE METHODS =====
            async loadTemplates() {
                try {
                    const keys = await this.storageList('template:');
                    this.templates = [];
                    
                    for (const key of keys) {
                        const templateData = await this.storageGet(key);
                        if (templateData) {
                            const template = JSON.parse(templateData);
                            const name = key.replace('template:', '');
                            this.templates.push({
                                name: name,
                                records: template.total_records,
                                fields: template.schema_fields.length,
                                data: template
                            });
                        }
                    }
                } catch (e) {
                    console.log('No templates found');
                }
            },
            
            async saveTemplate() {
                if (!this.newTemplateName.trim()) {
                    alert(this.txt.templates.name_placeholder);
                    return;
                }
                
                try {
                    const templateName = this.newTemplateName.trim();
                    await this.storageSet(`template:${templateName}`, JSON.stringify(this.config));
                    this.showSaveTemplateModal = false;
                    this.newTemplateName = '';
                    await this.loadTemplates();
                    this.activeTab = 'templates';
                } catch (e) {
                    console.error('Error saving template:', e);
                    alert('Error al guardar la plantilla');
                }
            },
            
            async loadTemplate(name) {
                try {
                    const templateData = await this.storageGet(`template:${name}`);
                    if (templateData) {
                        this.config = JSON.parse(templateData);
                        this.activeTab = 'sims';
                        this.showAutosaveIndicator();
                    }
                } catch (e) {
                    console.error('Error loading template:', e);
                }
            },
            
            async deleteTemplate(name) {
                if (confirm(`¿Eliminar plantilla "${name}"?`)) {
                    try {
                        await this.storageDelete(`template:${name}`);
                        await this.loadTemplates();
                    } catch (e) {
                        console.error('Error deleting template:', e);
                    }
                }
            },
            
            async duplicateTemplate(name) {
                const newName = prompt(`Nuevo nombre para la copia:`, `${name} (copia)`);
                if (newName && newName.trim()) {
                    try {
                        const templateData = await this.storageGet(`template:${name}`);
                        if (templateData) {
                            await this.storageSet(`template:${newName.trim()}`, templateData);
                            await this.loadTemplates();
                        }
                    } catch (e) {
                        console.error('Error duplicating template:', e);
                    }
                }
            },
            
            // ===== EXPORT/IMPORT =====
            exportConfig() {
                const dataStr = JSON.stringify(this.config, null, 2);
                const dataBlob = new Blob([dataStr], { type: 'application/json' });
                const url = URL.createObjectURL(dataBlob);
                const link = document.createElement('a');
                link.href = url;
                link.download = `${this.config.simulation_name}_config.json`;
                link.click();
                URL.revokeObjectURL(url);
            },
            
            importConfig(event) {
                const file = event.target.files[0];
                if (file) {
                    const reader = new FileReader();
                    reader.onload = (e) => {
                        try {
                            const imported = JSON.parse(e.target.result);
                            this.config = imported;
                            this.showAutosaveIndicator();
                        } catch (err) {
                            alert('Error al importar: archivo JSON inválido');
                        }
                    };
                    reader.readAsText(file);
                }
                event.target.value = '';
            },
            
            // ===== SCHEMA METHODS =====
            addField() { 
                this.config.schema_fields.push({
                    name: "nuevo", 
                    type: "int", 
                    min: 0, 
                    max: 100, 
                    null_percentage: 0
                });
            },
            
            removeField(i) { 
                this.config.schema_fields.splice(i, 1);
            },
            
            // ===== PREVIEW =====
            generatePreview() {
                const sample = {};

                if (this.config.device_count > 1) {
                    sample.sensor_id = "device_001";
                }

                this.config.schema_fields.forEach(field => {
                    switch(field.type) {
                        case 'int':
                            sample[field.name] = Math.floor(Math.random() * ((field.max || 100) - (field.min || 0)) + (field.min || 0));
                            break;
                        case 'float':
                            sample[field.name] = (Math.random() * ((field.max || 100) - (field.min || 0)) + (field.min || 0)).toFixed(2);
                            break;
                        case 'name':
                            sample[field.name] = "John Doe";
                            break;
                        case 'email':
                            sample[field.name] = "user@example.com";
                            break;
                        case 'city':
                            sample[field.name] = "Madrid";
                            break;
                        case 'country':
                            sample[field.name] = "España";
                            break;
                        case 'phone':
                            sample[field.name] = "+34 912 345 678";
                            break;
                        case 'address':
                            sample[field.name] = "Calle Mayor 123, 28013 Madrid";
                            break;
                        case 'company':
                            sample[field.name] = "Tech Solutions S.L.";
                            break;
                        case 'job':
                            sample[field.name] = "Software Engineer";
                            break;
                        case 'ip_address':
                            sample[field.name] = "192.168.1.100";
                            break;
                        case 'latitude':
                            sample[field.name] = 40.416775;
                            break;
                        case 'longitude':
                            sample[field.name] = -3.703790;
                            break;
                        case 'credit_card':
                            sample[field.name] = "4532-1234-5678-9010";
                            break;
                        case 'iban':
                            sample[field.name] = "ES9121000418450200051332";
                            break;
                        case 'url':
                            sample[field.name] = "https://example.com";
                            break;
                        case 'choice':
                            sample[field.name] = field.options && field.options.length > 0 ? field.options[0] : "Option1";
                            break;
                        case 'datetime':
                            sample[field.name] = new Date().toISOString();
                            break;
                        case 'uuid':
                            sample[field.name] = "550e8400-e29b-41d4-a716-446655440000";
                            break;
                        case 'timeseries':
                            const base = field.base_value || 50;
                            const trend = field.trend_slope || 0;
                            const amplitude = field.seasonal_amplitude || 0;
                            const period = field.seasonal_period || 10;
                            const noise = field.noise_level || 0;
                            const step = 0; // Preview always shows step 0
                            const trendComp = trend * step;
                            const seasonalComp = period > 0 ? amplitude * Math.sin(2 * Math.PI * step / period) : 0;
                            const noiseComp = noise > 0 ? (Math.random() * 2 - 1) * noise : 0;
                            sample[field.name] = parseFloat((base + trendComp + seasonalComp + noiseComp).toFixed(2));
                            break;
                        default:
                            sample[field.name] = "value";
                    }
                });

                // Add automatic _timestamp field (always included in generated data)
                sample._timestamp = new Date().toISOString();

                return JSON.stringify(sample, null, 2);
            },
            
            // ===== VALIDATION =====
            validateConfig() {
                if (!this.currentUser || !this.authToken) {
                    alert(this.txt.auth.login_required);
                    this.openAuth('login');
                    return false;
                }

                if (this.config.schema_fields.length === 0) {
                    alert(this.txt.validation.no_fields);
                    return false;
                }
                
                for (let field of this.config.schema_fields) {
                    if (!field.name || !field.type) {
                        alert(this.txt.validation.invalid_config);
                        return false;
                    }
                }

                const requiredBySink = {
                    mqtt: ['mqtt_host', 'mqtt_topic'],
                    kafka: ['kafka_bootstrap', 'kafka_topic'],
                    http: ['http_url'],
                    rabbitmq: ['rabbitmq_host', 'rabbitmq_queue'],
                    postgres: ['postgres_host', 'postgres_db', 'postgres_user', 'postgres_table'],
                    mongodb: ['mongodb_uri', 'mongodb_db', 'mongodb_collection'],
                    mysql: ['mysql_host', 'mysql_db', 'mysql_user', 'mysql_table']
                };

                const required = requiredBySink[this.config.target_type] || [];
                for (let key of required) {
                    const value = this.config[key];
                    if (value === null || value === undefined || String(value).trim() === '') {
                        alert(this.txt.validation.missing_sink);
                        return false;
                    }
                }
                
                return true;
            },
            
            // ===== SIMULATION METHODS =====
            getIcon(type) {
                const map = { 
                    'file': 'bi-file-earmark-text', 
                    'mqtt': 'bi-router', 
                    'kafka': 'bi-bricks', 
                    'http': 'bi-globe', 
                    'rabbitmq': 'bi-box-seam',
                    'postgres': 'bi-database',
                    'mongodb': 'bi-hdd',
                    'mysql': 'bi-server'
                };
                return map[type] || 'bi-question';
            },
            
            statusBadge(s) {
                return {
                    'running': 'bg-primary',
                    'completed': 'bg-success',
                    'stopped': 'bg-danger',
                    'paused': 'bg-warning',
                    'stopping': 'bg-warning',
                    'error': 'bg-danger'
                }[s] || 'bg-secondary';
            },
            
            async checkStatus() {
                try {
                    await this.apiFetch('/api/simulation/all');
                    this.serverStatus = true;
                } catch(e) { 
                    this.serverStatus = false; 
                }
            },
            
            async startSimulation() {
                if (!this.validateConfig()) {
                    return;
                }
                
                this.loading = true;
                try {
                    const response = await this.apiFetch('/api/simulation/start', { 
                        method: 'POST', 
                        headers: {'Content-Type': 'application/json'}, 
                        body: JSON.stringify(this.config) 
                    });
                    if (!response.ok) {
                        throw new Error(await this.apiError(response, 'Error'));
                    }
                    this.pollStatus();
                    this.activeTab = 'sims';
                } catch(e) { 
                    console.error(e);
                    alert('Error al iniciar la simulación: ' + e.message);
                }
                this.loading = false;
            },
            
            async stopSim(id) {
                await this.apiFetch(`/api/simulation/stop/${id}`, {method: 'POST'});
            },

            async pauseSim(id) {
                try {
                    await this.apiFetch(`/api/simulation/pause/${id}`, {method: 'POST'});
                } catch(e) {
                    console.error(e);
                }
            },

            async resumeSim(id) {
                try {
                    await this.apiFetch(`/api/simulation/resume/${id}`, {method: 'POST'});
                } catch(e) {
                    console.error(e);
                }
            },

            async pollStatus() {
                try {
                    const r = await this.apiFetch('/api/simulation/all');
                    if (!r.ok) return;
                    this.simulations = await r.json();
                    this.serverStatus = true;
                } catch(e) { 
                    this.serverStatus = false; 
                }
            },
            
            async loadFiles() {
                try {
                    const r = await this.apiFetch('/api/files');
                    if (!r.ok) return;
                    const d = await r.json();
                    this.files = d.files;
                } catch(e) {
                    console.error(e);
                }
            },

            async loadHistory() {
                try {
                    const r = await this.apiFetch('/api/simulation/history');
                    if (!r.ok) return;
                    const d = await r.json();
                    this.history = d.history || [];
                } catch(e) {
                    console.error(e);
                }
            },

            formatDate(isoString) {
                if (!isoString) return '-';
                const date = new Date(isoString);
                return date.toLocaleString(this.lang === 'es' ? 'es-ES' : 'en-US', {
                    year: 'numeric',
                    month: 'short',
                    day: 'numeric',
                    hour: '2-digit',
                    minute: '2-digit'
                });
            },

            async loadStats() {
                try {
                    const r = await this.apiFetch('/api/simulation/stats');
                    if (!r.ok) return;
                    const d = await r.json();
                    this.stats = d;
                } catch(e) {
                    console.error(e);
                }
            },

            formatNumber(num) {
                if (num >= 1000000) {
                    return (num / 1000000).toFixed(1) + 'M';
                } else if (num >= 1000) {
                    return (num / 1000).toFixed(1) + 'K';
                }
                return num.toString();
            },

            // ===== AI ASSISTANT =====
            async generateWithAI() {
                if (!this.aiDescription.trim()) {
                    return;
                }

                this.aiLoading = true;
                try {
                    const response = await this.apiFetch('/api/ai/generate-schema', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ description: this.aiDescription })
                    });

                    if (!response.ok) {
                        throw new Error(await this.apiError(response, 'Error generating schema'));
                    }

                    const data = await response.json();

                    // Update configuration with AI-generated schema
                    this.config.schema_fields = data.schema_fields;
                    this.config.simulation_name = data.simulation_name;
                    this.config.total_records = data.suggested_records;
                    if (data.suggested_target_type) {
                        this.config.target_type = data.suggested_target_type;
                    }
                    if (data.suggested_sink_config && typeof data.suggested_sink_config === 'object') {
                        Object.assign(this.config, data.suggested_sink_config);
                    }

                    // Close modal and show success
                    this.showAIAssistant = false;
                    this.aiDescription = '';
                    this.showAutosaveIndicator();

                    // Show a success notification
                    alert(this.txt.ai.success);

                } catch (error) {
                    console.error('Error generating schema:', error);
                    alert(this.txt.ai.error + ': ' + error.message);
                } finally {
                    this.aiLoading = false;
                }
            }
        }
    }).mount('#app');
