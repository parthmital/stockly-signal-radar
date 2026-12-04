import js from "@eslint/js";
import boundaries from "eslint-plugin-boundaries";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
	{ ignores: ["dist"] },
	{
		extends: [js.configs.recommended, ...tseslint.configs.recommended],
		files: ["**/*.{ts,tsx}"],
		languageOptions: {
			ecmaVersion: 2022,
			globals: globals.browser,
		},
		plugins: {
			"react-hooks": reactHooks,
			boundaries,
		},
		settings: {
			"boundaries/elements": [
				{ type: "components", pattern: "src/components" },
				{ type: "root", pattern: "src" },
			],
		},
		rules: {
			...reactHooks.configs.recommended.rules,
			"boundaries/dependencies": [
				"error",
				{
					default: "allow",
					policies: [
						{
							from: { element: { type: "components" } },
							disallow: [
								{ to: { element: { type: "root" }, internalPath: "App.tsx" } },
							],
						},
					],
				},
			],
		},
	},
);
