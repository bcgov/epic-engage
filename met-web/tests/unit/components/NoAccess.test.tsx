import '@testing-library/jest-dom';
import React from 'react';
import { render, screen } from '@testing-library/react';

const mockConfig = { AppConfig: { centreUrl: '' } };
jest.mock('config', () => mockConfig);

import NoAccess from 'routes/status/NoAccess';

describe('NoAccess', () => {
    const replace = jest.fn();
    const originalLocation = window.location;

    beforeAll(() => {
        Object.defineProperty(window, 'location', { configurable: true, value: { ...originalLocation, replace } });
    });

    afterAll(() => {
        Object.defineProperty(window, 'location', { configurable: true, value: originalLocation });
    });

    beforeEach(() => replace.mockClear());

    test('sends staff without access to EPIC.centre to request Engage', () => {
        mockConfig.AppConfig.centreUrl = 'https://system.eao.gov.bc.ca/';
        render(<NoAccess />);

        const url = 'https://system.eao.gov.bc.ca/request-access?app=epic_engage';
        expect(replace).toHaveBeenCalledWith(url);
        expect(screen.getByRole('link', { name: 'request access in EPIC.centre' })).toHaveAttribute('href', url);
    });

    test('keeps the email message where EPIC.centre is not configured', () => {
        mockConfig.AppConfig.centreUrl = '';
        render(<NoAccess />);

        expect(replace).not.toHaveBeenCalled();
        expect(screen.getByText(/an email has been sent to our administrators/)).toBeInTheDocument();
    });
});
