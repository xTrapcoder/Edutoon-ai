/**
 * EduToon is for one company's own staff: nobody registers themselves. An account is created only
 * from an administrator's invitation, which Clerk delivers as a link carrying a ticket
 * (`/sign-up?__clerk_ticket=...`). Without that ticket the sign-up page shows no form. This is a
 * second line behind the real one (the API's `not_invited` check, and the Clerk dashboard's
 * restricted sign-up mode): it stops a stranger being offered a registration form at all.
 *
 * `NEXT_PUBLIC_ALLOW_OPEN_SIGN_UP=true` re-opens the form, for the one-off creation of the first
 * administrator's account on a fresh Clerk instance. Leave it unset otherwise.
 */
export function signUpIsOpen(
  searchParams: Record<string, string | string[] | undefined>,
  allowOpenSignUp: string | undefined,
): boolean {
  if (allowOpenSignUp === 'true') return true;
  const ticket = searchParams['__clerk_ticket'];
  const value = Array.isArray(ticket) ? ticket[0] : ticket;
  return typeof value === 'string' && value.length > 0;
}
