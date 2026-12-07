import { describe, expect, it } from 'vitest';
import { signUpIsOpen } from './sign-up-access';

describe('signUpIsOpen', () => {
  it('is closed to anyone without an invitation ticket', () => {
    expect(signUpIsOpen({}, undefined)).toBe(false);
    expect(signUpIsOpen({ redirect_url: '/dashboard' }, undefined)).toBe(false);
  });

  it('is closed for an empty or missing ticket', () => {
    expect(signUpIsOpen({ __clerk_ticket: '' }, undefined)).toBe(false);
    expect(signUpIsOpen({ __clerk_ticket: undefined }, undefined)).toBe(false);
    expect(signUpIsOpen({ __clerk_ticket: [] }, undefined)).toBe(false);
  });

  it('is open to an invitation link', () => {
    expect(signUpIsOpen({ __clerk_ticket: 'abc' }, undefined)).toBe(true);
    expect(signUpIsOpen({ __clerk_ticket: ['abc', 'def'] }, undefined)).toBe(true);
  });

  it('is open only when the setting is exactly "true"', () => {
    expect(signUpIsOpen({}, 'true')).toBe(true);
    expect(signUpIsOpen({}, '1')).toBe(false);
    expect(signUpIsOpen({}, 'false')).toBe(false);
  });
});
