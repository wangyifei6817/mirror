const config = {
	port: 8080,
	address: "localhost",
	ipWhitelist: ["127.0.0.1", "::ffff:127.0.0.1", "::1"],
	language: "zh-cn",
	timeFormat: 24,
	units: "metric",
	logLevel: ["INFO", "LOG", "WARN", "ERROR"],
	electronOptions: {
		fullscreen: true,
		kiosk: true,
		autoHideMenuBar: true
	},
	modules: [
		{
			module: "clock",
			position: "fullscreen_above",
			config: {
				displayType: "digital",
				showDate: true,
				timeFormat: 24
			}
		},
		{
			module: "MMM-SmartMirror",
			position: "bottom_center",
			config: {
				apiBase: "http://127.0.0.1:8000",
				topicPrefix: "mirror/home",
				pollIntervalMs: 5000
			}
		}
	]
};

/*************** DO NOT EDIT THE LINE BELOW ***************/
if (typeof module !== "undefined") { module.exports = config; }
