/* global Module, Log */

Module.register("MMM-SmartMirror", {
	defaults: {
		apiBase: "http://127.0.0.1:8000",
		topicPrefix: "mirror/home",
		pollIntervalMs: 5000
	},

	start () {
		Log.info(`Starting module: ${this.name}`);
		this.state = {
			weather: null,
			forecast: null,
			outfit: null,
			chat: null,
			"chat/response": null,
			"voice/wake": null,
			"voice/transcript": null,
			agent: null,
			error: null
		};
		this.pollTimer = null;
		this.sendSocketNotification("INIT", this.config);
	},

	getStyles () {
		return ["MMM-SmartMirror.css"];
	},

	notificationReceived (notification, payload, sender) {
		if (notification === "ALL_MODULES_STARTED") {
			this.startPolling();
		}
	},

	startPolling () {
		if (this.pollTimer) return;
		this.sendSocketNotification("POLL", this.config);
		this.pollTimer = setInterval(() => {
			this.sendSocketNotification("POLL", this.config);
		}, this.config.pollIntervalMs || 5000);
	},

	stopPolling () {
		clearInterval(this.pollTimer);
		this.pollTimer = null;
	},

	socketNotificationReceived (notification, payload) {
		if (notification === "DATA") {
			Object.assign(this.state, payload);
			this.state.error = null;
			this.updateDom(300);
		} else if (notification === "ERROR") {
			this.state.error = payload && payload.message ? payload.message : String(payload);
			this.updateDom(300);
		}
	},

	makeSection (title, lines) {
		const section = document.createElement("div");
		section.className = "sm-section";

		const heading = document.createElement("div");
		heading.className = "sm-heading";
		heading.textContent = title;
		section.appendChild(heading);

		for (const line of lines) {
			if (line === null || line === undefined || line === "") continue;
			const row = document.createElement("div");
			row.className = "sm-row";
			row.textContent = line;
			section.appendChild(row);
		}
		return section;
	},

	getDom () {
		const wrapper = document.createElement("div");
		wrapper.className = "sm-root";

		const header = document.createElement("div");
		header.className = "sm-header";
		header.textContent = "智能镜 · 今日助手";
		const offline = this.state.agent && this.state.agent.offline;
		const badge = document.createElement("span");
		badge.className = "sm-badge" + (offline ? " sm-badge-offline" : "");
		badge.textContent = offline ? "离线模拟" : "实时";
		header.appendChild(badge);
		wrapper.appendChild(header);

		const w = this.state.weather && this.state.weather.data;
		const o = this.state.outfit && this.state.outfit.data;
		const wake = this.state["voice/wake"] && this.state["voice/wake"].state;
		const transcript = this.state["voice/transcript"] && this.state["voice/transcript"].text;
		const answer = this.state["chat/response"] && this.state["chat/response"].text;

		wrapper.appendChild(this.makeSection("天气", w ? [
			`${w.temp}°C  ${w.desc}`,
			`湿度 ${w.humidity}%  风速 ${w.windSpeed} m/s  降雨概率 ${Math.round((w.rainProb || 0) * 100)}%`
		] : ["等待天气数据…"]));

		wrapper.appendChild(this.makeSection("穿搭", o ? [
			o.advice,
			o.reason
		] : ["等待穿搭建议…"]));

		const chatLines = [
			transcript ? `我：${transcript}` : null,
			answer ? `镜：${answer}` : null,
			wake === "wake" ? "● 已唤醒" : null
		].filter(Boolean);
		wrapper.appendChild(this.makeSection(
			"对话",
			chatLines.length ? chatLines : ["说「小镜小镜」开始对话"]
		));

		if (this.state.error) {
			const err = document.createElement("div");
			err.className = "sm-error";
			err.textContent = `连接提示：${this.state.error}`;
			wrapper.appendChild(err);
		}

		return wrapper;
	},

	suspend () {
		this.stopPolling();
	},

	resume () {
		this.startPolling();
	}
});
