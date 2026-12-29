using System;
using System.IO;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Runtime.Versioning;

[SupportedOSPlatform("windows")]
internal static class Program
{
    private static string GetDacl(DirectoryInfo directory)
    {
        DirectorySecurity acl = directory.GetAccessControl();

        return acl.GetSecurityDescriptorSddlForm(
            AccessControlSections.Access);
    }

    private static int Main()
    {
        string workspace = Path.Combine(
            AppContext.BaseDirectory,
            "AclRoundTrip_" + Guid.NewGuid().ToString("N"));

        string parent = Path.Combine(workspace, "GuardedParent");

        bool originalCaptured = false;
        bool aclChangeAttempted = false;
        bool restoreVerified = false;

        DirectorySecurity? originalAcl = null;
        string? originalDacl = null;

        Console.WriteLine("=== ISOLATED ACL ROUND-TRIP PROBE ===");
        Console.WriteLine("Workspace: " + workspace);

        try
        {
            Directory.CreateDirectory(parent);

            DirectoryInfo directory = new(parent);

            originalAcl = directory.GetAccessControl();
            originalCaptured = true;

            originalDacl = GetDacl(directory);

            Console.WriteLine("Original DACL captured.");
            Console.WriteLine("Original SDDL: " + originalDacl);

            SecurityIdentifier sid =
                WindowsIdentity.GetCurrent().User
                ?? throw new InvalidOperationException(
                    "Current Windows user SID is unavailable.");

            FileSystemAccessRule denyRule = new(
                sid,
                FileSystemRights.DeleteSubdirectoriesAndFiles,
                InheritanceFlags.None,
                PropagationFlags.None,
                AccessControlType.Deny);

            DirectorySecurity changedAcl =
                directory.GetAccessControl();

            changedAcl.AddAccessRule(denyRule);

            aclChangeAttempted = true;
            directory.SetAccessControl(changedAcl);

            string changedDacl = GetDacl(directory);

            Console.WriteLine("Changed DACL applied.");
            Console.WriteLine("Changed SDDL: " + changedDacl);

            if (String.Equals(
                originalDacl,
                changedDacl,
                StringComparison.Ordinal))
            {
                throw new InvalidOperationException(
                    "DACL did not change after applying the deny rule.");
            }

            Console.WriteLine("PASS: DACL changed as expected.");
        }
        catch (Exception ex)
        {
            Console.WriteLine("TEST ERROR:");
            Console.WriteLine(ex);
        }
        finally
        {
            if (originalCaptured && aclChangeAttempted &&
                originalDacl is not null)
            {
                try
                {
                    DirectoryInfo directory = new(parent);

                    DirectorySecurity restoreAcl = new();

                    restoreAcl.SetSecurityDescriptorSddlForm(
                        originalDacl,
                        AccessControlSections.Access);

                    directory.SetAccessControl(restoreAcl);

                    string expectedDacl = originalDacl;

                    string actualDacl = GetDacl(directory);

                    Console.WriteLine("Expected restored SDDL: " + expectedDacl);
                    Console.WriteLine("Actual restored SDDL:   " + actualDacl);

                    if (!String.Equals(
                        expectedDacl,
                        actualDacl,
                        StringComparison.Ordinal))
                    {
                        throw new InvalidOperationException(
                            "Restored DACL differs from captured DACL.");
                    }

                    restoreVerified = true;
                    Console.WriteLine("PASS: DACL restoration verified.");
                }
                catch (Exception ex)
                {
                    Console.WriteLine("CRITICAL: ACL RESTORE NOT VERIFIED.");
                    Console.WriteLine(ex);
                }
            }
            else if (originalCaptured && !aclChangeAttempted)
            {
                restoreVerified = true;
                Console.WriteLine("ACL change was not attempted; restore not needed.");
            }
        }

        Console.WriteLine("Workspace preserved: " + workspace);

        if (!restoreVerified)
            return 2;

        return 0;
    }
}
