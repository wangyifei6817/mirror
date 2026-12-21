const NodeHelper = require("node_helper");
const Log = require("logger");
const mqtt = require("mqtt");

module.exports = NodeHelper.create({
	start () {
		this.client = null;
		this.config = null;
	},

	socketNotificationReceived (notification, payload) {
		if (notification === "INIT") {
			this.initMqtt(payload);
		} else if (notification === "POLL") {
			this.poll(payload);
		}
	},

	initMqtt (config) {
		if (this.client) return;
		this.config = config;
		const prefix = config.topicPrefix || "mirror/home";
		const topics = [
			`${prefix}/weather/current`,
			`${prefix}/weather/forecast`,
			`${prefix}/outfit/advice`,
			`${prefix}/chat/request`,
			`${prefix}/chat/response`,
			`${prefix}/voice/wake`,
			`${prefix}/voice/transcript`,
			`${prefix}/agent/status`
		];

		try {
			this.client = mqtt.connect("mqtt://127.0.0.1:1883");
		} catch (err) {
			this.sendSocketNotification("ERROR", { message: err.message });
			return;
		}

		this.client.on("connect", () => {
			Log.info("[MMM-SmartMirror] MQTT connected");
			this.client.subscribe(topics, (err) => {
				if (err) Log.error(`[MMM-SmartMirror] subscribe failed: ${err.message}`);
			});
		});

		this.client.on("message", (topic, message) => {
			let parsed;
			try {
				parsed = JSON.parse(message.toString());
			} catch (err) {
				return;
			}
			const key = topic.startsWith(`${prefix}/`) ? topic.slice(prefix.length + 1) : topic;
			this.sendSocketNotification("DATA", { [key]: parsed });
		});

		this.client.on("error", (err) => {
			this.sendSocketNotification("ERROR", { message: err.message });
		});
	},

	async poll (config) {
		const base = (config && config.apiBase) || "http://127.0.0.1:8000";
		try {
			const res = await fetch(`${base}/api/state`);
			if (!res.ok) throw new Error(`HTTP ${res.status}`);
			const data = await res.json();
			this.sendSocketNotification("DATA", {
				weather: data.weather,
				forecast: data.forecast,
				outfit: data.outfit,
				agent: data.agent,
				chat: data.chat
			});
		} catch (err) {
			this.sendSocketNotification("ERROR", { message: err.message });
		}
	},

	stop () {
		if (this.client) {
			this.client.end(true);
			this.client = null;
		}
	}
});
