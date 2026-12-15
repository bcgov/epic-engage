import { Grid, Link, Stack, Toolbar } from '@mui/material';
import React, { useEffect } from 'react';
import { MetHeader1, MetHeader4 } from 'components/shared/common';
import { AppConfig } from 'config';

// EPIC.centre files the request and emails Engage's admins
const requestAccessUrl = (centreUrl: string) =>
    centreUrl ? `${centreUrl.replace(/\/$/, '')}/request-access?app=epic_engage` : '';

const NoAccess = () => {
    const centreRequestUrl = requestAccessUrl(AppConfig.centreUrl);

    useEffect(() => {
        // Replace, so Back doesn't return here and redirect again
        if (centreRequestUrl) window.location.replace(centreRequestUrl);
    }, [centreRequestUrl]);

    return (
        <>
            <Toolbar />
            <Grid
                container
                direction="row"
                justifyContent="center"
                alignItems="center"
                spacing={1}
                padding={'2em 2em 1em 2em'}
            >
                <Grid item sm={10} md={6} justifyContent="center">
                    <Stack>
                        <MetHeader1 bold variant="h1" align="flex-start" sx={{ mb: 3 }}>
                            Access Request
                        </MetHeader1>
                        {centreRequestUrl ? (
                            <MetHeader4 variant="h2" align="flex-start">
                                Taking you to EPIC.centre to request access to EPIC.engage. If nothing happens,{' '}
                                <Link href={centreRequestUrl}>request access in EPIC.centre</Link>.
                            </MetHeader4>
                        ) : (
                            <MetHeader4 variant="h2" align="flex-start">
                                Your login was successful and an email has been sent to our administrators to request
                                your access. Once your request is processed, you'll get a notification email to confirm
                                you can now access MET with your credentials. Thank you.
                            </MetHeader4>
                        )}
                    </Stack>
                </Grid>
            </Grid>
        </>
    );
};

export default NoAccess;
