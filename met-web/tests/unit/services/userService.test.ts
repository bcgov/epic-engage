const mockKeycloak = {
    init: jest.fn().mockResolvedValue(true),
    loadUserInfo: jest.fn().mockResolvedValue({ sub: 'abc-123' }),
    token: 'token',
    authenticated: true,
};
jest.mock('constants/tenantConstants', () => ({ _kc: mockKeycloak }));

const mockPut = jest.fn();
jest.mock('apiManager/httpRequestHandler', () => ({ __esModule: true, default: { PutRequest: mockPut } }));

const mockGetMemberships = jest.fn();
jest.mock('services/membershipService', () => ({ getMembershipsByUser: mockGetMemberships }));

import type UserServiceType from 'services/userService';
import { userAuthentication } from 'services/userService/userSlice';

// initKeycloak runs once per module load, so each login needs a fresh copy
const login = async (roles: string[]) => {
    mockPut.mockResolvedValue({ data: { roles } });
    const dispatch = jest.fn();
    let service!: typeof UserServiceType;
    jest.isolateModules(() => {
        service = require('services/userService').default;
    });
    await service.initKeycloak(dispatch);
    return dispatch;
};

describe('initKeycloak', () => {
    beforeEach(() => {
        jest.useFakeTimers();
        mockGetMemberships.mockReset().mockRejectedValue(new Error('missing_a_valid_role'));
    });

    afterEach(() => jest.useRealTimers());

    test('logs in a user without roles, skipping the memberships lookup they may not call', async () => {
        const dispatch = await login([]);

        expect(mockGetMemberships).not.toHaveBeenCalled();
        expect(dispatch).toHaveBeenCalledWith(userAuthentication(true));
        expect(dispatch).not.toHaveBeenCalledWith(userAuthentication(false));
    });

    test('still looks up memberships for a user with roles', async () => {
        mockGetMemberships.mockResolvedValue([{ engagement_id: 7 }]);
        const dispatch = await login(['view_members']);

        expect(mockGetMemberships).toHaveBeenCalledWith({ user_external_id: 'abc-123' });
        expect(dispatch).toHaveBeenCalledWith(userAuthentication(true));
    });
});
