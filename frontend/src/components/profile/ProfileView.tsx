"use client";

import React, { useState, useEffect } from "react";
import {
  User,
  Lock,
  Building2,
  LogOut,
  CheckCircle2,
  ShieldCheck,
  Mail,
} from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { updateCurrentUserProfile, changeUserPassword } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { toast } from "@/components/ui/toast";
import { PasswordInput } from "./PasswordInput";

interface ProfileViewProps {
  onOpenSettings: () => void;
}

/**
 * Authenticated user profile management view for updating display name,
 * managing account password, and inspecting active workspace context.
 */
export const ProfileView: React.FC<ProfileViewProps> = ({ onOpenSettings }) => {
  const { user, activeWorkspace, activeRole, refreshProfile, logout } = useAuth();

  const [fullName, setFullName] = useState(user?.full_name || "");
  const [isSavingProfile, setIsSavingProfile] = useState(false);
  const [profileSaved, setProfileSaved] = useState(false);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [isSavingPassword, setIsSavingPassword] = useState(false);
  const [passwordSaved, setPasswordSaved] = useState(false);

  // [Sync] Keep local input aligned when AuthContext refreshes user data
  useEffect(() => {
    setFullName(user?.full_name || "");
  }, [user?.full_name]);

  const initials = (user?.full_name || user?.email || "U")
    .split(/[\s@._-]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() || "")
    .join("");

  const hasPassword = Boolean(user?.has_password);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSavingProfile(true);
    setProfileSaved(false);
    try {
      await updateCurrentUserProfile(fullName.trim());
      await refreshProfile();
      setProfileSaved(true);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to update profile");
    } finally {
      setIsSavingProfile(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPasswordSaved(false);

    if (newPassword.length < 8) {
      toast.error("New password must be at least 8 characters long.");
      return;
    }
    if (newPassword !== confirmPassword) {
      toast.error("New password and confirmation do not match.");
      return;
    }

    setIsSavingPassword(true);
    try {
      await changeUserPassword({
        currentPassword: hasPassword ? currentPassword : undefined,
        newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setPasswordSaved(true);
      await refreshProfile();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to update password");
    } finally {
      setIsSavingPassword(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto px-6 py-8 space-y-6">
      {/* Header Summary */}
      <div className="flex items-center justify-between gap-4 pb-6 border-b border-zinc-200">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-full bg-zinc-900 text-white flex items-center justify-center font-semibold text-base shrink-0">
            {initials || "U"}
          </div>
          <div>
            <h1 className="text-xl sm:text-2xl font-bold text-zinc-900 tracking-tight">
              {user?.full_name || user?.email || "User Profile"}
            </h1>
            <div className="flex items-center gap-2 text-xs text-zinc-500 mt-0.5">
              <Mail className="w-3.5 h-3.5" />
              <span>{user?.email}</span>
              <Badge variant="secondary" className="text-[11px] uppercase tracking-wide">
                {user?.auth_provider || "local"}
              </Badge>
              {user?.is_superadmin && (
                <Badge className="text-[11px] uppercase tracking-wide gap-1">
                  <ShieldCheck className="w-3 h-3" />
                  Superadmin
                </Badge>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Personal Information Card */}
      <section className="rounded-xl border border-zinc-200 bg-white p-6 space-y-4">
        <div className="flex items-center gap-2">
          <User className="w-4 h-4 text-zinc-600" />
          <h2 className="text-sm font-semibold text-zinc-900">Personal Information</h2>
        </div>

        <form onSubmit={handleSaveProfile} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="profile-email">Email Address</Label>
              <Input
                id="profile-email"
                type="email"
                value={user?.email || ""}
                disabled
                className="bg-zinc-50 text-zinc-500"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="profile-full-name">Full Name</Label>
              <Input
                id="profile-full-name"
                type="text"
                value={fullName}
                onChange={(e) => {
                  setFullName(e.target.value);
                  setProfileSaved(false);
                }}
                placeholder="Enter your full name"
                maxLength={120}
              />
            </div>
          </div>

          <div className="flex items-center justify-between pt-1">
            <div className="text-xs text-emerald-600 flex items-center gap-1.5">
              {profileSaved && (
                <>
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <span>Profile saved</span>
                </>
              )}
            </div>
            <Button
              type="submit"
              size="sm"
              disabled={isSavingProfile || fullName.trim() === (user?.full_name || "")}
            >
              {isSavingProfile ? "Saving..." : "Save Profile"}
            </Button>
          </div>
        </form>
      </section>

      {/* Password & Security Card */}
      <section className="rounded-xl border border-zinc-200 bg-white p-6 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Lock className="w-4 h-4 text-zinc-600" />
            <h2 className="text-sm font-semibold text-zinc-900">
              {hasPassword ? "Change Password" : "Set Password"}
            </h2>
          </div>
          {!hasPassword && (
            <span className="text-xs text-zinc-500">
              Signed in via external provider — add a password to enable email sign-in.
            </span>
          )}
        </div>

        <form onSubmit={handleChangePassword} className="space-y-4">
          {hasPassword && (
            <div className="space-y-1.5 max-w-sm">
              <Label htmlFor="current-password">Current Password</Label>
              <PasswordInput
                id="current-password"
                value={currentPassword}
                onChange={(e) => {
                  setCurrentPassword(e.target.value);
                  setPasswordSaved(false);
                }}
                required
                autoComplete="current-password"
              />
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="new-password">New Password</Label>
              <PasswordInput
                id="new-password"
                value={newPassword}
                onChange={(e) => {
                  setNewPassword(e.target.value);
                  setPasswordSaved(false);
                }}
                placeholder="Minimum 8 characters"
                required
                minLength={8}
                autoComplete="new-password"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="confirm-password">Confirm New Password</Label>
              <PasswordInput
                id="confirm-password"
                value={confirmPassword}
                onChange={(e) => {
                  setConfirmPassword(e.target.value);
                  setPasswordSaved(false);
                }}
                placeholder="Re-enter new password"
                required
                minLength={8}
                autoComplete="new-password"
              />
            </div>
          </div>

          <div className="flex items-center justify-between pt-1">
            <div className="text-xs text-emerald-600 flex items-center gap-1.5">
              {passwordSaved && (
                <>
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <span>Password updated</span>
                </>
              )}
            </div>
            <Button
              type="submit"
              size="sm"
              variant="outline"
              disabled={isSavingPassword || !newPassword || !confirmPassword}
            >
              {isSavingPassword
                ? "Updating..."
                : hasPassword
                ? "Update Password"
                : "Set Password"}
            </Button>
          </div>
        </form>
      </section>

      {/* Workspace & Session Card */}
      <section className="rounded-xl border border-zinc-200 bg-white p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-start gap-3">
          <Building2 className="w-4 h-4 text-zinc-600 mt-0.5" />
          <div>
            <h2 className="text-sm font-semibold text-zinc-900">Active Workspace</h2>
            <p className="text-xs text-zinc-500 mt-0.5">
              {activeWorkspace?.name || "Default Workspace"} • Role:{" "}
              <span className="font-medium text-zinc-700 capitalize">{activeRole || "member"}</span>
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Button type="button" variant="outline" size="sm" onClick={onOpenSettings}>
            Organization Settings
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => void logout()}
            className="text-red-600 hover:text-red-700 hover:bg-red-50 gap-1.5"
          >
            <LogOut className="w-3.5 h-3.5" />
            Sign Out
          </Button>
        </div>
      </section>
    </div>
  );
};
