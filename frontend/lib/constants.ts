import type { SelectOption } from "@/components/ui";

// Freelance categories for the profile dropdown (02_AppFlow §4.4 step 1).
export const CATEGORIES: SelectOption[] = [
  { value: "Web Development", label: "Web Development" },
  { value: "Mobile Development", label: "Mobile Development" },
  { value: "Design", label: "Design & Creative" },
  { value: "Writing", label: "Writing & Content" },
  { value: "Marketing", label: "Marketing & SEO" },
  { value: "Data", label: "Data & Analytics" },
  { value: "DevOps", label: "DevOps & Cloud" },
  { value: "Product", label: "Product & Management" },
  { value: "Other", label: "Other" },
];

// The 4 source adapters (04_TRD §4.1 / backend adapters).
export const PLATFORMS: SelectOption[] = [
  { value: "remoteok", label: "RemoteOK" },
  { value: "remotive", label: "Remotive" },
  { value: "himalayas", label: "Himalayas" },
  { value: "weworkremotely", label: "WeWorkRemotely" },
];

export const EXPERIENCE_LEVELS: SelectOption[] = [
  { value: "junior", label: "Junior" },
  { value: "mid", label: "Mid-level" },
  { value: "senior", label: "Senior" },
];

export const TONES: SelectOption[] = [
  { value: "formal", label: "Formal" },
  { value: "friendly", label: "Friendly" },
  { value: "direct", label: "Direct" },
];

export const LENGTHS: SelectOption[] = [
  { value: "short", label: "Short" },
  { value: "medium", label: "Medium" },
  { value: "long", label: "Long" },
];
