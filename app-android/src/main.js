import {
	createSSRApp
} from "vue";
import App from "./App.vue";
import i18n from "./i18n/index.js";
import { analyticsEventBatchCreateApi } from "./api/index.js";
import { getUser } from "./stores/auth.js";
import { installTracker } from "./utils/tracker.js";

export function createApp() {
	const app = createSSRApp(App);
	app.use(i18n);
	installTracker({ app, getUser, send: analyticsEventBatchCreateApi });
	return {
		app,
	};
}
