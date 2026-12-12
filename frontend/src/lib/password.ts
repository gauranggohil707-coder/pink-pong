const COMMON_PASSWORDS = new Set([
  "password",
  "password1",
  "password123",
  "12345678",
  "123456789",
  "1234567890",
  "qwerty123",
  "qwertyui",
  "admin123",
  "welcome1",
  "welcome123",
  "letmein1",
  "iloveyou",
  "cashflow",
  "cashflowagent",
  "cashflow123",
  "changeme",
  "abc12345",
  "pass1234",
  "test1234",
]);

export function validateEmail(email: string): string | null {
  const cleaned = email.trim().toLowerCase();
  if (!cleaned) {
    return "Email is required.";
  }
  const parts = cleaned.split("@");
  if (parts.length !== 2 || !parts[0] || !parts[1].includes(".")) {
    return "Enter a valid email address.";
  }
  return null;
}

export function validatePasswordStrength(
  password: string,
  email?: string
): string | null {
  if (password.length < 8) {
    return "Password must be at least 8 characters long.";
  }
  const lowered = password.trim().toLowerCase();
  if (COMMON_PASSWORDS.has(lowered)) {
    return "Password is too common. Choose a stronger password.";
  }
  if (email) {
    const local = email.split("@")[0]?.trim().toLowerCase() ?? "";
    if (local.length >= 4 && lowered.includes(local)) {
      return "Password should not contain your email name.";
    }
  }
  if (!/[A-Za-z]/.test(password) || !/\d/.test(password)) {
    return "Password must include at least one letter and one number.";
  }
  return null;
}
