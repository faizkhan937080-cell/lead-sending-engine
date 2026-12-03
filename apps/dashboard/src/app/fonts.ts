/** Font stack (PR #36). One job: Plus Jakarta Sans for headings and UI, Inter for body and chat, JetBrains Mono for numbers. */
import { Inter, JetBrains_Mono, Plus_Jakarta_Sans } from "next/font/google";

const display = Plus_Jakarta_Sans({ subsets: ["latin"], variable: "--font-display", display: "swap" });
const body = Inter({ subsets: ["latin"], variable: "--font-body", display: "swap" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono", display: "swap" });

export const fontVars = `${display.variable} ${body.variable} ${mono.variable}`;
